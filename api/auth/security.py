import hashlib
import hmac
import secrets
from typing import List, Optional

CSRF_DERIVATION_SALT = b"thinkgrow-admin-csrf-v1"

def hash_token(token: str) -> str:
    """Computes SHA-256 hash in lowercase hexadecimal format."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def generate_secure_token(nbytes: int = 32) -> str:
    """Generates cryptographically secure URL-safe random string."""
    return secrets.token_urlsafe(nbytes)

def derive_csrf_token(raw_session_token: str) -> str:
    """
    Derives a deterministic, cryptographically secure CSRF token from the session secret token.
    HMAC-SHA256(key=raw_session_token, data=CSRF_DERIVATION_SALT).
    Since raw_session_token is held strictly inside the HttpOnly __session cookie,
    an attacker on another origin cannot derive or read this token.
    Multiple tabs sharing the same session cookie deterministically derive the exact same CSRF token,
    eliminating multi-tab invalidation and race conditions.
    """
    return hmac.new(
        raw_session_token.encode("utf-8"),
        CSRF_DERIVATION_SALT,
        hashlib.sha256,
    ).hexdigest()

def constant_time_compare(val1: str, val2: str) -> bool:
    """Performs constant-time comparison to prevent timing attacks."""
    return hmac.compare_digest(val1.encode("utf-8"), val2.encode("utf-8"))

def is_origin_allowed(origin: Optional[str], allowed_origins: List[str]) -> bool:
    """
    Validates whether the incoming Origin header matches allowed admin origins exactly.
    Null/empty origin is rejected for mutating cross-site requests.
    """
    if not origin:
        return False
    clean_origin = origin.rstrip("/")
    for allowed in allowed_origins:
        if clean_origin == allowed.rstrip("/"):
            return True
    return False
