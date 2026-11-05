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

LAST_SEEN_WRITE_INTERVAL_SECONDS = 60


def last_seen_is_stale(last_seen_at: Optional[str], now: Optional[datetime] = None) -> bool:
    """True when last_seen_at is missing, unreadable or older than the write interval."""
    idle = idle_seconds(last_seen_at, now)
    return idle is None or idle >= LAST_SEEN_WRITE_INTERVAL_SECONDS


def idle_seconds(last_seen_at: Optional[str], now: Optional[datetime] = None) -> Optional[float]:
    """Seconds since last_seen_at, or None when it is missing or unreadable."""
    if not last_seen_at:
        return None
    try:
        seen = datetime.fromisoformat(str(last_seen_at).replace("Z", "+00:00"))
    except ValueError:
        return None
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    return ((now or datetime.now(timezone.utc)) - seen).total_seconds()


def update_last_seen(session_hash: str) -> None:
    """Updates last_seen_at timestamp on session activity."""
    try:
        db = get_firestore_db()
        doc_ref = db.collection(COLLECTION_NAME).document(session_hash)
        doc_ref.update({"last_seen_at": _now_iso()})
    except Exception:
        # Non-fatal if update fails
        pass
