from datetime import datetime, timezone
from typing import List, Optional
from api.repositories.firestore import get_firestore_db

COLLECTION_NAME = "adminUsers"

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def get_admin_user(uid: str) -> Optional[dict]:
    """Retrieves authoritative admin user record from adminUsers/{uid}."""
    db = get_firestore_db()
    doc_ref = db.collection(COLLECTION_NAME).document(uid)
    snap = doc_ref.get()
    if not snap.exists:
        return None
    return snap.to_dict()

def create_or_update_admin_user(
    uid: str,
    email: str,
    active: bool,
    permissions: List[str],
) -> dict:
    """Creates or updates admin user in adminUsers/{uid}."""
    db = get_firestore_db()
    doc_ref = db.collection(COLLECTION_NAME).document(uid)
    now = _now_iso()

    snap = doc_ref.get()
    if snap.exists:
        data = snap.to_dict() or {}
        revision = data.get("revision", 1) + 1
        created_at = data.get("created_at", now)
    else:
        revision = 1
        created_at = now

    record = {
        "schema_version": 1,
        "uid": uid,
        "email": email,
        "active": active,
        "permissions": permissions,
        "revision": revision,
        "created_at": created_at,
        "updated_at": now,
    }
    doc_ref.set(record)
    return record
