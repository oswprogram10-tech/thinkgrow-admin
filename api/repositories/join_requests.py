import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException
from api.firebase_init import get_firestore_client
from api.repositories.audit import record_audit_event
from api.repositories.firestore import run_in_transaction
from api.repositories.operations import check_and_reserve_operation, complete_operation_in_transaction
from api.repositories.pagination import apply_cursor, decode_cursor, encode_cursor, get_query_count

logger = logging.getLogger(__name__)

COLLECTION_NAME = "teacherJoinRequests"
EMAIL_INDEX_COLLECTION = "teacherJoinRequestEmailIndex"
INVITES_COLLECTION = "schoolInvites"
SCHOOLS_COLLECTION = "schools"
SIGNUP_JOBS_COLLECTION = "schoolSignupRequests"

def _now_utc() -> datetime:
    return datetime.now(timezone.utc)

def _now_iso() -> str:
    return _now_utc().isoformat()

def _parse_iso(s: str) -> datetime:
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    return datetime.fromisoformat(s)

def _expiry_at(value: Any) -> Optional[datetime]:
    """Parse an optional ISO timestamp; malformed or naive values are ignored."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = _parse_iso(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)

def _signup_job_id(request: Dict[str, Any]) -> str:
    # Import lazily: teacher_applications imports this module for the expiry hook.
    from api.repositories.teacher_applications import _signup_job_id as build_signup_job_id
    return build_signup_job_id(request)

def expire_stale_requests_for_invite(
    invite_id: str,
    db=None,
    now: Optional[datetime] = None,
) -> int:
    """Release seats held by expired requests that were created with this invite.

    Runs lazily right before capacity is needed, so no scheduler is required.
    Each candidate is re-read and re-checked in its own transaction; a request
    that changed in the meantime is skipped.
    """
    if db is None:
        db = get_firestore_client()

    now_dt = now or _now_utc()
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)
    now_dt = now_dt.astimezone(timezone.utc)

    candidates: List[str] = []
    for snapshot in db.collection(COLLECTION_NAME).where("invite_id", "==", invite_id).stream():
        request = snapshot.to_dict() or {}
        status = request.get("status")
        if status == "pending":
            expires_at = _expiry_at(request.get("request_expires_at"))
        elif status in ("approved", "completing"):
            expires_at = _expiry_at(request.get("approval_expires_at"))
        else:
            continue
        if expires_at is None or expires_at > now_dt:
            continue
        if status == "completing" and _has_active_signup_lease(db, request, now_dt):
            continue
        candidates.append(snapshot.id)

    expired = 0
    for request_id in candidates:
        if _expire_request(request_id, now_dt, db):
            expired += 1
    return expired

def _signup_job_snapshot(db, request: Dict[str, Any], transaction=None):
    job_id = _signup_job_id(request)
    job_ref = db.collection(SIGNUP_JOBS_COLLECTION).document(job_id)
    return job_ref.get(transaction=transaction)

def _has_active_signup_lease(db, request: Dict[str, Any], now_dt: datetime) -> bool:
    snapshot = _signup_job_snapshot(db, request)
    if not snapshot.exists:
        return False
    lease = _expiry_at((snapshot.to_dict() or {}).get("processing_until"))
    return lease is not None and lease > now_dt

def _expire_request(request_id: str, now_dt: datetime, db) -> bool:
    now_str = now_dt.isoformat()
    expired = {"done": False}

    def _txn(transaction):
        req_ref = db.collection(COLLECTION_NAME).document(request_id)
        req_snap = req_ref.get(transaction=transaction)
        if not req_snap.exists:
            return
        current = req_snap.to_dict() or {}
        status = current.get("status")
        if status == "pending":
            expires_at = _expiry_at(current.get("request_expires_at"))
        elif status in ("approved", "completing"):
            expires_at = _expiry_at(current.get("approval_expires_at"))
        else:
            return
        if expires_at is None or expires_at > now_dt:
            return
        if status == "completing":
            job_snap = _signup_job_snapshot(db, current, transaction=transaction)
            if job_snap.exists:
                lease = _expiry_at((job_snap.to_dict() or {}).get("processing_until"))
                if lease is not None and lease > now_dt:
                    return

        # Read the email index before any write: Firestore requires all reads first.
        email_hash = current.get("email_hash")
        email_ref = None
        email_snap = None
        if email_hash:
            email_ref = db.collection(EMAIL_INDEX_COLLECTION).document(email_hash)
            email_snap = email_ref.get(transaction=transaction)

        if current.get("capacity_reserved"):
            invite_id = current.get("invite_id")
            if invite_id:
                invite_ref = db.collection(INVITES_COLLECTION).document(invite_id)
                invite_snap = invite_ref.get(transaction=transaction)
                if invite_snap.exists:
                    invite_data = invite_snap.to_dict() or {}
                    updated_invite = dict(invite_data)
                    updated_invite["reserved_uses"] = max(0, int(invite_data.get("reserved_uses", 1)) - 1)
                    updated_invite["revision"] = int(invite_data.get("revision", 0)) + 1
                    updated_invite["updated_at"] = now_str
                    transaction.set(invite_ref, updated_invite)

        updated_req = dict(current)
        updated_req["status"] = "expired"
        updated_req["capacity_reserved"] = False
        updated_req["revision"] = int(current.get("revision", 0)) + 1
        updated_req["updated_at"] = now_str
        updated_req["public_reason"] = ("신청 유효기간이 지났습니다." if status == "pending"
                                        else "승인 유효기간이 지났습니다.")
        transaction.set(req_ref, updated_req)

        if email_snap and email_snap.exists:
            email_data = email_snap.to_dict() or {}
            if email_data.get("active_request_id") == request_id:
                transaction.delete(email_ref)

        record_audit_event(
            admin_uid="system:join-request-expiry",
            action="join_requests.expire",
            target_type="join_request",
            target_id=request_id,
            before_summary={"status": status, "revision": current.get("revision")},
            after_summary={"status": "expired", "revision": updated_req["revision"]},
            result="success",
            transaction=transaction,
        )
        expired["done"] = True

    run_in_transaction(db, _txn)
    return expired["done"]

def list_join_requests(
    school_id: Optional[str] = None,
    status: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    page_size: int = 20,
    cursor: Optional[str] = None,
    db = None,
) -> Tuple[List[Dict[str, Any]], int, int, Optional[str], bool]:
    """
    Bounded join requests query using Firestore queries and cursor pagination.
    Prevents reading the entire collection into memory.
    """
    if db is None:
        db = get_firestore_client()

    filters: Dict[str, Any] = {
        "school_id": school_id,
        "status": status,
        "from_date": from_date,
        "to_date": to_date,
    }

    q = db.collection(COLLECTION_NAME)
    if school_id:
        q = q.where("school_id", "==", school_id)
    if status:
        q = q.where("status", "==", status)
    if from_date:
        q = q.where("created_at", ">=", from_date)
    if to_date:
        q = q.where("created_at", "<=", to_date)

    q = q.order_by("created_at", direction="DESCENDING").order_by("__name__", direction="DESCENDING")
    total_count = get_query_count(q)

    # Bounded pending count query
    pending_q = db.collection(COLLECTION_NAME).where("status", "==", "pending")
    if school_id:
        pending_q = pending_q.where("school_id", "==", school_id)
    pending_count = get_query_count(pending_q)

    if cursor:
        c_data = decode_cursor(cursor, filters, "created_at")
        q = apply_cursor(q, c_data)

    stream_q = q.limit(page_size + 1)
    snaps = list(stream_q.stream())

    has_more = len(snaps) > page_size
    page_snaps = snaps[:page_size]

    # Batch read or cache school names for page
    schools_cache: Dict[str, str] = {}
    items: List[Dict[str, Any]] = []

    for doc_snap in page_snaps:
        d = doc_snap.to_dict()
        s_id = d.get("school_id")
        if s_id:
            if s_id not in schools_cache:
                s_doc = db.collection(SCHOOLS_COLLECTION).document(s_id).get()
                schools_cache[s_id] = s_doc.to_dict().get("name") if s_doc.exists else "Unknown School"
            d["school_name"] = schools_cache[s_id]
        items.append(d)

    next_cursor = None
    if has_more and page_snaps:
        last_snap = page_snaps[-1]
        last_data = last_snap.to_dict()
        next_cursor = encode_cursor("created_at", last_data.get("created_at", ""), last_snap.id, filters)

    return items, pending_count, total_count, next_cursor, has_more

def get_join_request(request_id: str, db = None) -> Optional[Dict[str, Any]]:
    if db is None:
        db = get_firestore_client()

    snapshot = db.collection(COLLECTION_NAME).document(request_id).get()
    if not snapshot.exists:
        return None

    d = snapshot.to_dict()
    s_id = d.get("school_id")
    if s_id:
        s_doc = db.collection(SCHOOLS_COLLECTION).document(s_id).get()
        if s_doc.exists:
            d["school_name"] = s_doc.to_dict().get("name")

    return d

def approve_join_request(
    admin_uid: str,
    request_id: str,
    expected_revision: int,
    approval_days: int = 7,
    request_id_op: Optional[str] = None,
    db = None,
) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()

    # Release seats from expired requests before the capacity check below.
    try:
        request_snap = db.collection(COLLECTION_NAME).document(request_id).get()
        if request_snap.exists:
            invite_id_to_clean = (request_snap.to_dict() or {}).get("invite_id")
            if invite_id_to_clean:
                expire_stale_requests_for_invite(invite_id_to_clean, db=db)
    except Exception:
        logger.warning("Failed to expire stale join requests before approving %s", request_id)

    payload_data = {
        "request_id": request_id,
        "expected_revision": expected_revision,
        "approval_days": approval_days,
    }

    now_dt = _now_utc()
    now_str = now_dt.isoformat()
    expired_result = object()

    def _txn(transaction):
        req_ref = db.collection(COLLECTION_NAME).document(request_id)
        req_snap = req_ref.get(transaction=transaction)
        if not req_snap.exists:
            raise HTTPException(status_code=404, detail="Teacher join request not found")

        current_req = req_snap.to_dict()
        if current_req.get("status") == "expired":
            # Lazy cleanup may have expired this request just before the
            # transaction started; report expiry rather than a revision race.
            raise HTTPException(
                status_code=409,
                detail="Teacher join request has expired. Cannot approve expired request."
            )
        if current_req["revision"] != expected_revision:
            raise HTTPException(
                status_code=409,
                detail=f"Revision conflict: current revision is {current_req['revision']}, expected {expected_revision}."
            )

        if current_req.get("status") != "pending":
            raise HTTPException(
                status_code=409,
                detail=f"Cannot approve request with status '{current_req.get('status')}'. Must be 'pending'."
            )

        # P1 Check: request_expires_at > server UTC now
        req_expires_at_str = current_req.get("request_expires_at")
        try:
            if not isinstance(req_expires_at_str, str) or not req_expires_at_str.strip():
                raise ValueError("missing expiration")
            req_expires_at = _parse_iso(req_expires_at_str)
            if req_expires_at.tzinfo is None:
                raise ValueError("expiration must include a timezone")
            request_expired = req_expires_at.astimezone(timezone.utc) <= now_dt
        except (TypeError, ValueError):
            # Missing or malformed expiration fails closed.
            request_expired = True

        if request_expired:
            expired_req = dict(current_req)
            expired_req["status"] = "expired"
            expired_req["capacity_reserved"] = False
            expired_req["revision"] = expected_revision + 1
            expired_req["updated_at"] = now_str

            email_hash = current_req.get("email_hash")
            email_ref = None
            email_snap = None
            if email_hash:
                email_ref = db.collection(EMAIL_INDEX_COLLECTION).document(email_hash)
                email_snap = email_ref.get(transaction=transaction)

            transaction.set(req_ref, expired_req)
            # Do not clear a newer request's email index if it has replaced this one.
            if email_snap and email_snap.exists:
                email_data = email_snap.to_dict()
                if email_data.get("active_request_id") == request_id:
                    transaction.delete(email_ref)

            record_audit_event(
                admin_uid=admin_uid,
                action="join_requests.expire",
                target_type="join_request",
                target_id=request_id,
                before_summary={"status": current_req.get("status"), "revision": expected_revision},
                after_summary={"status": "expired", "revision": expired_req["revision"]},
                result="success",
                transaction=transaction,
            )
            # Commit the expiry transition first; the public endpoint reports 409 after commit.
            return expired_result

        school_id = current_req["school_id"]
        school_ref = db.collection(SCHOOLS_COLLECTION).document(school_id)
        school_snap = school_ref.get(transaction=transaction)
        if not school_snap.exists:
            raise HTTPException(status_code=404, detail="Target school not found")
        school_data = school_snap.to_dict()
        if school_data.get("status") != "active":
            raise HTTPException(
                status_code=409,
                detail=f"Cannot approve request for school in status '{school_data.get('status')}'. Must be 'active'."
            )

        invite_id = current_req["invite_id"]
        invite_ref = db.collection(INVITES_COLLECTION).document(invite_id)
        invite_snap = invite_ref.get(transaction=transaction)
        if not invite_snap.exists:
            raise HTTPException(status_code=404, detail="Invite code not found")

        invite_data = invite_snap.to_dict()

        # P1 Check: verify request.school_id == invite.school_id
        if current_req.get("school_id") != invite_data.get("school_id"):
            raise HTTPException(
                status_code=409,
                detail="Join request school_id does not match the school_id of the invite code used."
            )

        # P1 Check: verify request.invite_generation == invite.generation
        if current_req.get("invite_generation") != invite_data.get("generation"):
            raise HTTPException(
                status_code=409,
                detail=f"Join request invite generation ({current_req.get('invite_generation')}) does not match current invite generation ({invite_data.get('generation')}). Invite code was rotated or mismatched."
            )

        if invite_data.get("status") != "active":
            raise HTTPException(
                status_code=409,
                detail=f"Invite code is not active (status: {invite_data.get('status')})."
            )

        invite_expires_at = _parse_iso(invite_data["expires_at"])
        if invite_expires_at < now_dt:
            raise HTTPException(status_code=409, detail="Invite code has expired.")

        successful_uses = invite_data.get("successful_uses", 0)
        reserved_uses = invite_data.get("reserved_uses", 0)
        max_uses = invite_data.get("max_uses", 100)

        # AT06: Atomic capacity check inside transaction
        if successful_uses + reserved_uses >= max_uses:
            raise HTTPException(
                status_code=409,
                detail="Invite capacity limit reached. No seats available to approve this request."
            )

        # Check idempotency inside transaction
        existing_op_id = check_and_reserve_operation(
            transaction=transaction,
            admin_uid=admin_uid,
            operation="join_requests.approve",
            request_id=request_id_op,
            payload_data=payload_data,
            db=db,
        )
        if existing_op_id:
            # Operation was already completed
            return current_req

        candidate_expiry = now_dt + timedelta(days=approval_days)
        final_approval_expiry = min(candidate_expiry, invite_expires_at)

        # 1. Update invite: increment reserved_uses
        updated_invite = dict(invite_data)
        updated_invite["reserved_uses"] = reserved_uses + 1
        updated_invite["revision"] = invite_data["revision"] + 1
        updated_invite["updated_at"] = now_str
        transaction.set(invite_ref, updated_invite)

        # 2. Update join request
        updated_req = dict(current_req)
        updated_req["status"] = "approved"
        updated_req["approval_expires_at"] = final_approval_expiry.isoformat()
        updated_req["approval_revision"] = expected_revision + 1
        updated_req["decided_by_admin_uid"] = admin_uid
        updated_req["decided_at"] = now_str
        updated_req["capacity_reserved"] = True
        updated_req["revision"] = expected_revision + 1
        updated_req["updated_at"] = now_str
        transaction.set(req_ref, updated_req)

        # 3. Update email index
        email_hash = current_req.get("email_hash")
        if email_hash:
            email_ref = db.collection(EMAIL_INDEX_COLLECTION).document(email_hash)
            transaction.set(email_ref, {
                "schema_version": 1,
                "email_hash": email_hash,
                "active_request_id": request_id,
                "school_id": school_id,
                "status": "approved",
                "updated_at": now_str,
            }, merge=True)

        # 4. Audit log
        record_audit_event(
            admin_uid=admin_uid,
            action="join_requests.approve",
            target_type="join_request",
            target_id=request_id,
            before_summary={"status": "pending", "revision": expected_revision},
            after_summary={
                "status": "approved",
                "revision": updated_req["revision"],
                "approval_expires_at": updated_req["approval_expires_at"],
                "invite_id": invite_id,
            },
            result="success",
            request_id=request_id_op,
            transaction=transaction,
        )

        complete_operation_in_transaction(
            transaction=transaction,
            admin_uid=admin_uid,
            operation="join_requests.approve",
            request_id=request_id_op,
            payload_data=payload_data,
            result_id=request_id,
            db=db,
        )

        updated_req["school_name"] = school_data.get("name")
        return updated_req

    result = run_in_transaction(db, _txn)
    if result is expired_result:
        raise HTTPException(
            status_code=409,
            detail="Teacher join request has expired. Cannot approve expired request."
        )
    return result

def reject_join_request(
    admin_uid: str,
    request_id: str,
    expected_revision: int,
    public_reason: Optional[str] = None,
    internal_note: Optional[str] = None,
    db = None,
) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()

    now_str = _now_iso()

    def _txn(transaction):
        req_ref = db.collection(COLLECTION_NAME).document(request_id)
        req_snap = req_ref.get(transaction=transaction)
        if not req_snap.exists:
            raise HTTPException(status_code=404, detail="Teacher join request not found")

        current_req = req_snap.to_dict()
        if current_req["revision"] != expected_revision:
            raise HTTPException(
                status_code=409,
                detail=f"Revision conflict: current revision is {current_req['revision']}, expected {expected_revision}."
            )

        if current_req.get("status") != "pending":
            raise HTTPException(
                status_code=409,
                detail=f"Cannot reject request with status '{current_req.get('status')}'. Must be 'pending'."
            )

        updated_req = dict(current_req)
        updated_req["status"] = "rejected"
        updated_req["public_reason"] = public_reason
        updated_req["internal_note"] = internal_note
        updated_req["decided_by_admin_uid"] = admin_uid
        updated_req["decided_at"] = now_str
        updated_req["capacity_reserved"] = False
        updated_req["revision"] = expected_revision + 1
        updated_req["updated_at"] = now_str
        transaction.set(req_ref, updated_req)

        # Release email index so applicant can re-apply if appropriate
        email_hash = current_req.get("email_hash")
        if email_hash:
            email_ref = db.collection(EMAIL_INDEX_COLLECTION).document(email_hash)
            transaction.delete(email_ref)

        record_audit_event(
            admin_uid=admin_uid,
            action="join_requests.reject",
            target_type="join_request",
            target_id=request_id,
            before_summary={"status": "pending", "revision": expected_revision},
            after_summary={
                "status": "rejected",
                "revision": updated_req["revision"],
                "public_reason": public_reason,
            },
            result="success",
            transaction=transaction,
        )

        return updated_req

    return run_in_transaction(db, _txn)

def revoke_approval(
    admin_uid: str,
    request_id: str,
    expected_revision: int,
    db = None,
) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()

    now_str = _now_iso()

    def _txn(transaction):
        req_ref = db.collection(COLLECTION_NAME).document(request_id)
        req_snap = req_ref.get(transaction=transaction)
        if not req_snap.exists:
            raise HTTPException(status_code=404, detail="Teacher join request not found")

        current_req = req_snap.to_dict()
        if current_req["revision"] != expected_revision:
            raise HTTPException(
                status_code=409,
                detail=f"Revision conflict: current revision is {current_req['revision']}, expected {expected_revision}."
            )

        status = current_req.get("status")
        if status in ("completing", "completed"):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot revoke approval for request in '{status}' status."
            )
        if status != "approved":
            raise HTTPException(
                status_code=409,
                detail=f"Cannot revoke approval for request with status '{status}'. Must be 'approved'."
            )

        # Release capacity if reserved
        if current_req.get("capacity_reserved"):
            invite_id = current_req["invite_id"]
            invite_ref = db.collection(INVITES_COLLECTION).document(invite_id)
            invite_snap = invite_ref.get(transaction=transaction)
            if invite_snap.exists:
                inv_data = invite_snap.to_dict()
                updated_inv = dict(inv_data)
                updated_inv["reserved_uses"] = max(0, inv_data.get("reserved_uses", 1) - 1)
                updated_inv["revision"] = inv_data["revision"] + 1
                updated_inv["updated_at"] = now_str
                transaction.set(invite_ref, updated_inv)

        updated_req = dict(current_req)
        updated_req["status"] = "revoked"
        updated_req["capacity_reserved"] = False
        updated_req["decided_by_admin_uid"] = admin_uid
        updated_req["decided_at"] = now_str
        updated_req["public_reason"] = "Approval administratively revoked by operator"
        updated_req["revision"] = expected_revision + 1
        updated_req["updated_at"] = now_str
        transaction.set(req_ref, updated_req)

        # Delete email index
        email_hash = current_req.get("email_hash")
        if email_hash:
            email_ref = db.collection(EMAIL_INDEX_COLLECTION).document(email_hash)
            transaction.delete(email_ref)

        record_audit_event(
            admin_uid=admin_uid,
            action="join_requests.revoke_approval",
            target_type="join_request",
            target_id=request_id,
            before_summary={"status": "approved", "revision": expected_revision},
            after_summary={"status": "revoked", "revision": updated_req["revision"]},
            result="success",
            transaction=transaction,
        )

        return updated_req

    return run_in_transaction(db, _txn)
