from datetime import datetime, timezone
from typing import Optional
from api.repositories.firestore import get_firestore_db

COLLECTION_NAME = "adminSessions"

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def create_admin_session(
    uid: str,
    session_hash: str,
    csrf_hash: str,
    auth_time: int,
    expires_at: datetime,
) -> dict:
    """
    Creates an authoritative admin session document in adminSessions/{session_hash}.
    Purpose is strictly locked to 'admin'.
    """
    db = get_firestore_db()
    doc_ref = db.collection(COLLECTION_NAME).document(session_hash)
    now = _now_iso()

    record = {
        "schema_version": 1,
        "session_hash": session_hash,
        "uid": uid,
        "purpose": "admin",
        "csrf_hash": csrf_hash,
        "auth_time": auth_time,
        "expires_at": expires_at.isoformat(),
        "revoked": False,
        "created_at": now,
        "last_seen_at": now,
    }
    doc_ref.set(record)
    return record

def get_admin_session(session_hash: str) -> Optional[dict]:
    """Retrieves session document by its session_hash."""
    db = get_firestore_db()
    doc_ref = db.collection(COLLECTION_NAME).document(session_hash)
    snap = doc_ref.get()
    if not snap.exists:
        return None
    return snap.to_dict()

def revoke_admin_session(session_hash: str) -> bool:
    """Marks a session document as revoked."""
    db = get_firestore_db()
    doc_ref = db.collection(COLLECTION_NAME).document(session_hash)
    snap = doc_ref.get()
    if not snap.exists:
        return False
    doc_ref.update({
        "revoked": True,
        "last_seen_at": _now_iso(),
    })
    return True

def update_last_seen(session_hash: str) -> None:
    """Updates last_seen_at timestamp on session activity."""
    try:
        db = get_firestore_db()
        doc_ref = db.collection(COLLECTION_NAME).document(session_hash)
        doc_ref.update({"last_seen_at": _now_iso()})
    except Exception:
        # Non-fatal if update fails
        pass
