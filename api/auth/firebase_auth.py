import logging
import threading
import time
from typing import Any, Callable, Dict, Optional
from firebase_admin import auth, exceptions as fb_exceptions
from api.firebase_init import ensure_firebase_initialized
from api.models.errors import AdminAppException, UnauthenticatedException

logger = logging.getLogger(__name__)

_custom_verifier: Optional[Callable[[str, bool], dict]] = None
_custom_user_getter: Optional[Callable[[str], Optional[Dict[str, Any]]]] = None

# The live account check runs on every admin request. A remote Firebase Auth
# lookup costs a round trip each time, so a found record is reused for a short
# window. Disabling or revoking an account still takes effect within this many
# seconds; signing out revokes the server session immediately and is not cached.
USER_RECORD_CACHE_SECONDS = 30.0
_user_record_cache: Dict[str, tuple] = {}
_user_record_cache_lock = threading.Lock()


def clear_user_record_cache() -> None:
    with _user_record_cache_lock:
        _user_record_cache.clear()

def set_custom_token_verifier(verifier: Optional[Callable[[str, bool], dict]]) -> None:
    """Injects a custom token verifier for testing without real Auth service."""
    global _custom_verifier
    _custom_verifier = verifier

def set_custom_user_getter(getter: Optional[Callable[[str], Optional[Dict[str, Any]]]]) -> None:
    """Injects a custom user record getter for testing."""
    global _custom_user_getter
    _custom_user_getter = getter

def verify_firebase_id_token(id_token: str, check_revoked: bool = True) -> dict:
    """
    Verifies Firebase Auth ID token and returns decoded claims.
    Guarantees Firebase Admin initialization prior to verification.
    Distinguishes client authentication failure (401) from infrastructure failure (503).
    """
    global _custom_verifier
    if _custom_verifier is not None:
        return _custom_verifier(id_token, check_revoked)

    # Ensure SDK is initialized before calling verify_id_token
    try:
        ensure_firebase_initialized()
    except Exception as e:
        logger.error("Failed to initialize Firebase Admin SDK: %s", type(e).__name__)
        raise AdminAppException(
            code="SERVICE_UNAVAILABLE",
            message="인증 서비스를 초기화할 수 없습니다. 잠시 후 다시 시도해 주세요.",
            status_code=503,
            retryable=True,
        )

    try:
        decoded = auth.verify_id_token(id_token, check_revoked=check_revoked)
        return decoded
    except auth.RevokedIdTokenError:
        raise UnauthenticatedException("인증 토큰이 폐기되었습니다. 다시 로그인해 주세요.")
    except auth.ExpiredIdTokenError:
        raise UnauthenticatedException("인증 토큰이 만료되었습니다. 다시 로그인해 주세요.")
    except auth.InvalidIdTokenError:
        raise UnauthenticatedException("유효하지 않은 Firebase 인증 토큰입니다.")
    except fb_exceptions.FirebaseError as e:
        logger.error("Firebase Auth SDK error during token verification: %s", type(e).__name__)
        raise AdminAppException(
            code="SERVICE_UNAVAILABLE",
            message="인증 서비스 통신 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.",
            status_code=503,
            retryable=True,
        )
    except Exception as e:
        logger.error("Unexpected error during token verification: %s", type(e).__name__)
        raise UnauthenticatedException("유효하지 않은 Firebase 인증 토큰입니다.")

def get_firebase_user_record(uid: str) -> Optional[Dict[str, Any]]:
    """
    Retrieves Firebase Auth user record to verify account status (disabled, tokens revoked, etc.).
    Returns dict with keys: 'uid', 'disabled', 'tokens_valid_after_timestamp'.
    """
    global _custom_user_getter
    if _custom_user_getter is not None:
        return _custom_user_getter(uid)

    now = time.monotonic()
    with _user_record_cache_lock:
        cached = _user_record_cache.get(uid)
    if cached is not None and now - cached[0] < USER_RECORD_CACHE_SECONDS:
        return dict(cached[1])

    try:
        ensure_firebase_initialized()
        user = auth.get_user(uid)
        valid_after_millis = user.tokens_valid_after_timestamp or 0
        valid_after_sec = int(valid_after_millis / 1000)
        record = {
            "uid": user.uid,
            "disabled": user.disabled,
            "tokens_valid_after_timestamp": valid_after_sec,  # epoch seconds
        }
        with _user_record_cache_lock:
            _user_record_cache[uid] = (now, record)
        return dict(record)
    except auth.UserNotFoundError:
        return None
    except fb_exceptions.FirebaseError as e:
        logger.error("Firebase Auth SDK error during get_user(%s): %s", uid, type(e).__name__)
        raise AdminAppException(
            code="SERVICE_UNAVAILABLE",
            message="사용자 인증 상태를 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.",
            status_code=503,
            retryable=True,
        )
    except Exception as e:
        logger.error("Unexpected error during get_user(%s): %s", uid, type(e).__name__)
        return None
