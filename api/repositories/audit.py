import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from api.firebase_init import get_firestore_client
from api.repositories.pagination import apply_cursor, decode_cursor, encode_cursor, get_query_count

COLLECTION_NAME = "adminAuditLogs"

SENSITIVE_KEYS = {
    "raw_code", "code", "token", "token_hash", "applicant_key",
    "applicant_key_hash", "password", "internal_note", "csrf_hash",
    "session_hash", "secret"
}

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def sanitize_summary(data: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not data:
        return None
    clean = {}
    for k, v in data.items():
        if k.lower() in SENSITIVE_KEYS:
            continue
        if isinstance(v, dict):
            clean[k] = sanitize_summary(v)
        else:
            clean[k] = v
    return clean

def record_audit_event(
    admin_uid: str,
    action: str,
    target_type: str,
    target_id: str,
    before_summary: Optional[Dict[str, Any]] = None,
    after_summary: Optional[Dict[str, Any]] = None,
    result: str = "success",
    request_id: Optional[str] = None,
    transaction = None,
    db = None,
) -> Dict[str, Any]:
    event_id = f"aud_{secrets.token_urlsafe(16)}"
    now = _now_iso()

    event = {
        "schema_version": 1,
        "event_id": event_id,
        "admin_uid": admin_uid,
        "action": action,
        "target_type": target_type,
        "target_id": target_id,
        "before_summary": sanitize_summary(before_summary),
        "after_summary": sanitize_summary(after_summary),
        "result": result,
        "request_id": request_id,
        "timestamp": now,
    }

    if db is None:
        db = get_firestore_client()
    doc_ref = db.collection(COLLECTION_NAME).document(event_id)
    if transaction is not None:
        transaction.set(doc_ref, event)
    else:
        doc_ref.set(event)
    return event

def list_audit_events(
    action: Optional[str] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    admin_uid: Optional[str] = None,
    page_size: int = 20,
    cursor: Optional[str] = None,
    db = None,
) -> Tuple[List[Dict[str, Any]], int, Optional[str], bool]:
    if db is None:
        db = get_firestore_client()

    filters: Dict[str, Any] = {
        "action": action,
        "target_type": target_type,
        "target_id": target_id,
        "admin_uid": admin_uid,
    }

    q = db.collection(COLLECTION_NAME)
    if action:
        q = q.where("action", "==", action)
    if target_type:
        q = q.where("target_type", "==", target_type)
    if target_id:
        q = q.where("target_id", "==", target_id)
    if admin_uid:
        q = q.where("admin_uid", "==", admin_uid)

    q = q.order_by("timestamp", direction="DESCENDING").order_by("__name__", direction="DESCENDING")
    total_count = get_query_count(q)

    if cursor:
        c_data = decode_cursor(cursor, filters, "timestamp")
        q = apply_cursor(q, c_data)

    stream_q = q.limit(page_size + 1)
    snaps = list(stream_q.stream())

    has_more = len(snaps) > page_size
    page_snaps = snaps[:page_size]
    events = [s.to_dict() for s in page_snaps]

    next_cursor = None
    if has_more and page_snaps:
        last_snap = page_snaps[-1]
        last_data = last_snap.to_dict()
        next_cursor = encode_cursor("timestamp", last_data.get("timestamp", ""), last_snap.id, filters)

    return events, total_count, next_cursor, has_more
