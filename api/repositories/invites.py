import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException
from api.firebase_init import get_firestore_client
from api.repositories.audit import record_audit_event
from api.repositories.firestore import run_in_transaction
from api.repositories.operations import check_and_reserve_operation, complete_operation_in_transaction
from api.repositories.pagination import apply_cursor, decode_cursor, encode_cursor, get_query_count

COLLECTION_NAME = "schoolInvites"
SCHOOLS_COLLECTION = "schools"

def _now_utc() -> datetime:
    return datetime.now(timezone.utc)

def _now_iso() -> str:
    return _now_utc().isoformat()

def generate_invite_credentials() -> Tuple[str, str, str]:
    """
    Generates a secure invite ID, raw token string, and SHA-256 hash.
    Format: SGI1.<invite_id>.<secret>
    Entropy: 256 bits (secrets.token_urlsafe(32)), exceeding 192 bits requirement.
    """
    invite_id = f"inv_{secrets.token_urlsafe(12)}"
    secret = secrets.token_urlsafe(32)
    raw_code = f"SGI1.{invite_id}.{secret}"
    token_hash = hashlib.sha256(raw_code.encode("utf-8")).hexdigest()
    return invite_id, raw_code, token_hash

def sanitize_invite_doc(doc: Dict[str, Any]) -> Dict[str, Any]:
    """
    Removes sensitive token_hash from invite doc for API responses.
    """
    clean = dict(doc)
    clean.pop("token_hash", None)
    clean.pop("hash_version", None)
    return clean

def issue_invite(
    admin_uid: str,
    school_id: str,
    max_uses: int = 100,
    expires_days: int = 30,
    memo: Optional[str] = None,
    request_id: Optional[str] = None,
    db = None,
) -> Tuple[Dict[str, Any], str]:
    if db is None:
        db = get_firestore_client()

    payload_data = {
        "school_id": school_id,
        "max_uses": max_uses,
        "expires_days": expires_days,
        "memo": memo,
    }

    invite_id, raw_code, token_hash = generate_invite_credentials()
    now = _now_iso()
    expires_at = (_now_utc() + timedelta(days=expires_days)).isoformat()

    def _txn(transaction):
        # 1. School status verification in transaction (P1: only active schools can issue)
        school_ref = db.collection(SCHOOLS_COLLECTION).document(school_id)
        school_snap = school_ref.get(transaction=transaction)
        if not school_snap.exists:
            raise HTTPException(status_code=404, detail="Target school not found")

        school_data = school_snap.to_dict()
        school_status = school_data.get("status")
        if school_status != "active":
            raise HTTPException(
                status_code=409,
                detail=f"Cannot issue invite code for school in status '{school_status}'. School must be 'active'."
            )

        # 2. Check idempotency in transaction
        existing_op_id = check_and_reserve_operation(
            transaction=transaction,
            admin_uid=admin_uid,
            operation="invites.issue",
            request_id=request_id,
            payload_data=payload_data,
            db=db,
        )
        if existing_op_id:
            raise HTTPException(
                status_code=409,
                detail=f"Invite issue request_id '{request_id}' was already executed. Plaintext invite code cannot be retrieved again; please rotate or issue a new code."
            )

        # 3. Determine highest generation
        gen_query = db.collection(COLLECTION_NAME).where("school_id", "==", school_id).order_by("generation", direction="DESCENDING").limit(1)
        gen_snaps = list(gen_query.stream(transaction=transaction))
        generation = 1
        if gen_snaps:
            generation = gen_snaps[0].to_dict().get("generation", 0) + 1

        doc = {
            "schema_version": 1,
            "invite_id": invite_id,
            "school_id": school_id,
            "token_hash": token_hash,
            "hash_version": "sha256-v1",
            "status": "active",
            "expires_at": expires_at,
            "max_uses": max_uses,
            "successful_uses": 0,
            "reserved_uses": 0,
            "created_by_admin_uid": admin_uid,
            "generation": generation,
            "revision": 1,
            "memo": memo,
            "created_at": now,
            "updated_at": now,
        }

        doc_ref = db.collection(COLLECTION_NAME).document(invite_id)
        transaction.set(doc_ref, doc)

        complete_operation_in_transaction(
            transaction=transaction,
            admin_uid=admin_uid,
            operation="invites.issue",
            request_id=request_id,
            payload_data=payload_data,
            result_id=invite_id,
            db=db,
        )

        record_audit_event(
            admin_uid=admin_uid,
            action="invites.issue",
            target_type="invite",
            target_id=invite_id,
            before_summary=None,
            after_summary={
                "school_id": school_id,
                "generation": generation,
                "max_uses": max_uses,
                "expires_at": expires_at,
            },
            result="success",
            request_id=request_id,
            transaction=transaction,
        )

        return sanitize_invite_doc(doc)

    clean_doc = run_in_transaction(db, _txn)
    return clean_doc, raw_code

def list_invites_for_school(
    school_id: str,
    page_size: int = 50,
    cursor: Optional[str] = None,
    db = None,
) -> Tuple[List[Dict[str, Any]], int, Optional[str], bool]:
    if db is None:
        db = get_firestore_client()

    filters = {"school_id": school_id}
    q = db.collection(COLLECTION_NAME).where("school_id", "==", school_id).order_by("generation", direction="DESCENDING").order_by("__name__", direction="DESCENDING")
    total_count = get_query_count(q)

    if cursor:
        c_data = decode_cursor(cursor, filters, "generation")
        q = apply_cursor(q, c_data)

    stream_q = q.limit(page_size + 1)
    snaps = list(stream_q.stream())

    has_more = len(snaps) > page_size
    page_snaps = snaps[:page_size]
    invites = [sanitize_invite_doc(s.to_dict()) for s in page_snaps]

    next_cursor = None
    if has_more and page_snaps:
        last_snap = page_snaps[-1]
        last_data = last_snap.to_dict()
        next_cursor = encode_cursor("generation", last_data.get("generation", 0), last_snap.id, filters)

    return invites, total_count, next_cursor, has_more

def get_invite(invite_id: str, include_hash: bool = False, db = None) -> Optional[Dict[str, Any]]:
    if db is None:
        db = get_firestore_client()

    snapshot = db.collection(COLLECTION_NAME).document(invite_id).get()
    if not snapshot.exists:
        return None
    d = snapshot.to_dict()
    if not include_hash:
        return sanitize_invite_doc(d)
    return d

def revoke_invite(
    admin_uid: str,
    invite_id: str,
    expected_revision: int,
    db = None,
) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()

    def _txn(transaction):
        doc_ref = db.collection(COLLECTION_NAME).document(invite_id)
        snapshot = doc_ref.get(transaction=transaction)
        if not snapshot.exists:
            raise HTTPException(status_code=404, detail="Invite not found")

        current = snapshot.to_dict()
        if current["revision"] != expected_revision:
            raise HTTPException(
                status_code=409,
                detail=f"Revision conflict: current revision is {current['revision']}, expected {expected_revision}."
            )

        updated = dict(current)
        updated["status"] = "revoked"
        updated["revision"] = expected_revision + 1
        updated["updated_at"] = _now_iso()

        transaction.set(doc_ref, updated)

        record_audit_event(
            admin_uid=admin_uid,
            action="invites.revoke",
            target_type="invite",
            target_id=invite_id,
            before_summary={"status": current["status"], "revision": current["revision"]},
            after_summary={"status": updated["status"], "revision": updated["revision"]},
            result="success",
            transaction=transaction,
        )

        return sanitize_invite_doc(updated)

    return run_in_transaction(db, _txn)

def rotate_invite(
    admin_uid: str,
    invite_id: str,
    expected_revision: int,
    max_uses: int = 100,
    expires_days: int = 30,
    memo: Optional[str] = None,
    request_id: Optional[str] = None,
    db = None,
) -> Tuple[Dict[str, Any], str]:
    if db is None:
        db = get_firestore_client()

    payload_data = {
        "invite_id": invite_id,
        "expected_revision": expected_revision,
        "max_uses": max_uses,
        "expires_days": expires_days,
        "memo": memo,
    }

    new_invite_id, raw_code, token_hash = generate_invite_credentials()
    now = _now_iso()
    expires_at = (_now_utc() + timedelta(days=expires_days)).isoformat()

    def _txn(transaction):
        doc_ref = db.collection(COLLECTION_NAME).document(invite_id)
        snapshot = doc_ref.get(transaction=transaction)
        if not snapshot.exists:
            raise HTTPException(status_code=404, detail="Invite not found")

        current = snapshot.to_dict()
        if current["revision"] != expected_revision:
            raise HTTPException(
                status_code=409,
                detail=f"Revision conflict: current revision is {current['revision']}, expected {expected_revision}."
            )

        school_id = current["school_id"]
        # P1 Fix: verify school status is active before allowing rotation
        school_ref = db.collection(SCHOOLS_COLLECTION).document(school_id)
        school_snap = school_ref.get(transaction=transaction)
        if not school_snap.exists:
            raise HTTPException(status_code=404, detail="Target school not found")

        school_data = school_snap.to_dict()
        school_status = school_data.get("status")
        if school_status != "active":
            raise HTTPException(
                status_code=409,
                detail=f"Cannot rotate invite code for school in status '{school_status}'. School must be 'active'."
            )

        # Check idempotency
        existing_op_id = check_and_reserve_operation(
            transaction=transaction,
            admin_uid=admin_uid,
            operation="invites.rotate",
            request_id=request_id,
            payload_data=payload_data,
            db=db,
        )
        if existing_op_id:
            raise HTTPException(
                status_code=409,
                detail=f"Invite rotation request_id '{request_id}' was already executed. Plaintext code cannot be retrieved again."
            )

        # 1. Revoke old invite
        revoked_old = dict(current)
        revoked_old["status"] = "revoked"
        revoked_old["revision"] = expected_revision + 1
        revoked_old["updated_at"] = now
        transaction.set(doc_ref, revoked_old)

        # 2. Create new generation invite
        new_doc = {
            "schema_version": 1,
            "invite_id": new_invite_id,
            "school_id": school_id,
            "token_hash": token_hash,
            "hash_version": "sha256-v1",
            "status": "active",
            "expires_at": expires_at,
            "max_uses": max_uses,
            "successful_uses": 0,
            "reserved_uses": 0,
            "created_by_admin_uid": admin_uid,
            "generation": current.get("generation", 1) + 1,
            "revision": 1,
            "memo": memo,
            "created_at": now,
            "updated_at": now,
        }
        new_doc_ref = db.collection(COLLECTION_NAME).document(new_invite_id)
        transaction.set(new_doc_ref, new_doc)

        record_audit_event(
            admin_uid=admin_uid,
            action="invites.rotate",
            target_type="invite",
            target_id=new_invite_id,
            before_summary={"old_invite_id": invite_id, "generation": current.get("generation", 1)},
            after_summary={"new_invite_id": new_invite_id, "generation": new_doc["generation"]},
            result="success",
            request_id=request_id,
            transaction=transaction,
        )

        complete_operation_in_transaction(
            transaction=transaction,
            admin_uid=admin_uid,
            operation="invites.rotate",
            request_id=request_id,
            payload_data=payload_data,
            result_id=new_invite_id,
            db=db,
        )

        return sanitize_invite_doc(new_doc)

    new_doc_clean = run_in_transaction(db, _txn)
    return new_doc_clean, raw_code
