import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException
from api.firebase_init import get_firestore_client
from api.repositories.audit import record_audit_event
from api.repositories.firestore import run_in_transaction
from api.repositories.operations import check_and_reserve_operation, complete_operation_in_transaction
from api.repositories.pagination import apply_cursor, decode_cursor, encode_cursor, get_query_count

COLLECTION_NAME = "schools"

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def normalize_name_key(name: str) -> str:
    return "".join(name.lower().split())

def create_school(
    admin_uid: str,
    name: str,
    region: str,
    institution_code: Optional[str] = None,
    request_id: Optional[str] = None,
    db = None,
) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()

    payload_data = {
        "name": name.strip(),
        "region": region.strip(),
        "institution_code": institution_code.strip() if institution_code else None,
    }

    school_id = f"sch_{secrets.token_urlsafe(12)}"
    now = _now_iso()

    doc = {
        "schema_version": 1,
        "school_id": school_id,
        "name": name.strip(),
        "name_key": normalize_name_key(name),
        "region": region.strip(),
        "institution_code": institution_code.strip() if institution_code else None,
        "status": "active",
        "created_at": now,
        "updated_at": now,
        "revision": 1,
    }

    def _txn(transaction):
        existing_result_id = check_and_reserve_operation(
            transaction=transaction,
            admin_uid=admin_uid,
            operation="schools.create",
            request_id=request_id,
            payload_data=payload_data,
            db=db,
        )

        if existing_result_id:
            existing_snap = db.collection(COLLECTION_NAME).document(existing_result_id).get(transaction=transaction)
            if existing_snap.exists:
                return existing_snap.to_dict()

        doc_ref = db.collection(COLLECTION_NAME).document(school_id)
        transaction.set(doc_ref, doc)

        complete_operation_in_transaction(
            transaction=transaction,
            admin_uid=admin_uid,
            operation="schools.create",
            request_id=request_id,
            payload_data=payload_data,
            result_id=school_id,
            db=db,
        )

        record_audit_event(
            admin_uid=admin_uid,
            action="schools.create",
            target_type="school",
            target_id=school_id,
            before_summary=None,
            after_summary={"name": doc["name"], "region": doc["region"], "status": doc["status"]},
            result="success",
            request_id=request_id,
            transaction=transaction,
        )

        return doc

    return run_in_transaction(db, _txn)

def get_school(school_id: str, db = None) -> Optional[Dict[str, Any]]:
    if db is None:
        db = get_firestore_client()

    snapshot = db.collection(COLLECTION_NAME).document(school_id).get()
    if not snapshot.exists:
        return None
    return snapshot.to_dict()

def update_school(
    admin_uid: str,
    school_id: str,
    expected_revision: int,
    name: Optional[str] = None,
    region: Optional[str] = None,
    institution_code: Optional[str] = None,
    status: Optional[str] = None,
    db = None,
) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()

    def _txn(transaction):
        doc_ref = db.collection(COLLECTION_NAME).document(school_id)
        snapshot = doc_ref.get(transaction=transaction)
        if not snapshot.exists:
            raise HTTPException(status_code=404, detail="School not found")

        current = snapshot.to_dict()
        if current["revision"] != expected_revision:
            raise HTTPException(
                status_code=409,
                detail=f"Revision conflict: current revision is {current['revision']}, expected {expected_revision}."
            )

        before_summary = {
            "name": current["name"],
            "region": current["region"],
            "institution_code": current.get("institution_code"),
            "status": current["status"],
            "revision": current["revision"],
        }

        updated = dict(current)
        if name is not None:
            updated["name"] = name.strip()
            updated["name_key"] = normalize_name_key(name)
        if region is not None:
            updated["region"] = region.strip()
        if institution_code is not None:
            updated["institution_code"] = institution_code.strip() if institution_code else None
        if status is not None:
            updated["status"] = status

        updated["revision"] = expected_revision + 1
        updated["updated_at"] = _now_iso()

        transaction.set(doc_ref, updated)

        after_summary = {
            "name": updated["name"],
            "region": updated["region"],
            "institution_code": updated.get("institution_code"),
            "status": updated["status"],
            "revision": updated["revision"],
        }

        record_audit_event(
            admin_uid=admin_uid,
            action="schools.update",
            target_type="school",
            target_id=school_id,
            before_summary=before_summary,
            after_summary=after_summary,
            result="success",
            transaction=transaction,
        )

        return updated

    return run_in_transaction(db, _txn)

def list_schools(
    query: Optional[str] = None,
    status: Optional[str] = None,
    page_size: int = 20,
    cursor: Optional[str] = None,
    db = None,
) -> Tuple[List[Dict[str, Any]], int, Optional[str], bool]:
    """
    Bounded school query with prefix-based search and filter-bound cursor pagination.
    Rules:
      - Prefix search operates on 'name_key' (lowercased, whitespace-stripped).
      - Status filter filters on 'status'.
      - The page fetch is limited to page_size + 1 documents; total_count uses an aggregation.
    """
    if db is None:
        db = get_firestore_client()

    filters: Dict[str, Any] = {"status": status, "query": query}
    q = db.collection(COLLECTION_NAME)

    if status:
        q = q.where("status", "==", status)

    sort_field = "created_at"
    if query:
        norm = normalize_name_key(query)
        q = q.where("name_key", ">=", norm).where("name_key", "<=", norm + "\uf8ff").order_by("name_key")
        sort_field = "name_key"
    else:
        q = q.order_by("created_at", direction="DESCENDING")
    # Firestore's default index uses the primary sort direction for document IDs.
    q = q.order_by("__name__", direction="ASCENDING" if query else "DESCENDING")

    total_count = get_query_count(q)

    if cursor:
        cursor_data = decode_cursor(cursor, filters, sort_field)
        q = apply_cursor(q, cursor_data)

    # Bounded read: read at most page_size + 1
    stream_q = q.limit(page_size + 1)
    snaps = list(stream_q.stream())

    has_more = len(snaps) > page_size
    page_snaps = snaps[:page_size]
    items = [s.to_dict() for s in page_snaps]

    next_cursor = None
    if has_more and page_snaps:
        last_snap = page_snaps[-1]
        last_doc = last_snap.to_dict()
        sort_val = last_doc.get(sort_field)
        next_cursor = encode_cursor(sort_field, sort_val, last_snap.id, filters)

    return items, total_count, next_cursor, has_more
