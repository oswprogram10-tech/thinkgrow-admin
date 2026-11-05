from datetime import datetime, timezone
from typing import Callable, Optional
from fastapi import Depends, Request
from api.config import settings
from api.models.admin import AdminProfile
from api.models.errors import (
    AdminForbiddenException,
    AdminNotActiveException,
    CsrfInvalidException,
    OriginMismatchException,
    SessionExpiredException,
    SessionRevokedException,
    UnauthenticatedException,
)
from api.auth.firebase_auth import get_firebase_user_record
from api.auth.security import constant_time_compare, derive_csrf_token, hash_token, is_origin_allowed
from api.repositories.admin_sessions import (
    get_admin_session,
    idle_seconds,
    last_seen_is_stale,
    revoke_admin_session,
    update_last_seen,
)
from api.repositories.admin_users import get_admin_user

def get_current_admin(request: Request) -> AdminProfile:
    """
    Authoritative dependency to extract and validate the active admin session.
    Verifies:
      1. __session cookie presence
      2. adminSessions lookup by session_hash
      3. purpose == 'admin' (strictly blocks teacher/student sessions)
      4. revoked == False
      5. expires_at > now
      6. adminUsers/{uid} active status and permissions
      7. Firebase Auth live state (R02: account disabled, user deleted, tokens revoked after session auth_time)
      8. For mutating requests (POST/PUT/PATCH/DELETE), validates Origin and derived session CSRF token (R03).
    """
    cookie_token = request.cookies.get(settings.cookie_name)
    if not cookie_token:
        raise UnauthenticatedException("관리자 세션 쿠키(__session)가 없습니다. 로그인해 주세요.")

    session_hash = hash_token(cookie_token)
    session_data = get_admin_session(session_hash)
    if not session_data:
        raise UnauthenticatedException("유효하지 않은 관리자 세션입니다.")

    if session_data.get("purpose") != "admin":
        raise UnauthenticatedException("관리자 전용 세션이 아닙니다. 교사/학생 세션은 관리자 기능을 이용할 수 없습니다.")

    if session_data.get("revoked", False):
        raise SessionRevokedException()

    expires_at_str = session_data.get("expires_at")
    if not expires_at_str:
        raise SessionExpiredException()

    try:
        expires_at = datetime.fromisoformat(expires_at_str)
        if datetime.now(timezone.utc) >= expires_at:
            raise SessionExpiredException()
    except ValueError:
        raise SessionExpiredException()

    # Idle timeout: no operator request for session_idle_timeout_seconds.
    # last_seen_at is written at most once a minute, so this can end a session
    # up to a minute early; the unauthenticated keep-warm ping never touches it.
    idle = idle_seconds(session_data.get("last_seen_at"))
    if idle is not None and idle >= settings.session_idle_timeout_seconds:
        revoke_admin_session(session_hash)
        raise SessionExpiredException("15분 동안 조작이 없어 자동으로 로그아웃되었습니다. 다시 로그인해 주세요.")

    uid = session_data.get("uid")
    if not uid:
        raise UnauthenticatedException("세션에 관리자 식별자가 없습니다.")

    # 1. Authoritative admin record in adminUsers/{uid}
    admin_record = get_admin_user(uid)
    if not admin_record:
        raise AdminNotActiveException("등록된 관리자 명부에 존재하지 않는 계정입니다.")

    if not admin_record.get("active", False):
        raise AdminNotActiveException("해당 관리자 계정은 비활성화 상태입니다.")

    # 2. Authoritative live Firebase Auth account status check (R02)
    fb_user = get_firebase_user_record(uid)
    if not fb_user:
        raise AdminNotActiveException("존재하지 않는 Firebase 인증 계정입니다.")

    if fb_user.get("disabled", False):
        raise AdminNotActiveException("Firebase 인증 계정이 비활성화되었습니다.")

    # Check refresh tokens revocation
    tokens_valid_after = fb_user.get("tokens_valid_after_timestamp")
    session_auth_time = session_data.get("auth_time")
    if tokens_valid_after is not None and session_auth_time is not None:
        if tokens_valid_after > 0 and session_auth_time < tokens_valid_after:
            revoke_admin_session(session_hash)
            raise SessionRevokedException("인증 토큰이 폐기되었습니다. 다시 로그인해 주세요.")

    # 3. Mutating HTTP methods require CSRF and Origin checks (R03)
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        if not is_origin_allowed(origin, settings.allowed_origins):
            raise OriginMismatchException(f"허용되지 않은 Origin({origin})에서의 변경 요청입니다.")

        csrf_token = request.headers.get("x-csrf-token")
        if not csrf_token:
            raise CsrfInvalidException("X-CSRF-Token 헤더가 누락되었습니다.")

        # Derived CSRF token validation
        expected_csrf = derive_csrf_token(cookie_token)
        if not constant_time_compare(csrf_token, expected_csrf):
            raise CsrfInvalidException("제출된 CSRF 토큰이 세션과 일치하지 않습니다.")

        expected_csrf_hash = session_data.get("csrf_hash", "")
        if not constant_time_compare(hash_token(csrf_token), expected_csrf_hash):
            raise CsrfInvalidException("제출된 CSRF 토큰 해시가 세션과 일치하지 않습니다.")

    # Update last seen timestamp at most once a minute; a write on every
    # request added a Firestore round trip to each click.
    if last_seen_is_stale(session_data.get("last_seen_at")):
        update_last_seen(session_hash)

    # Attach session metadata to request state
    request.state.session_hash = session_hash
    request.state.raw_session_token = cookie_token
    request.state.admin_uid = uid
    request.state.auth_time = session_data.get("auth_time", 0)

    return AdminProfile(
        uid=uid,
        email=admin_record.get("email", ""),
        permissions=admin_record.get("permissions", []),
    )

def require_recent_auth(request: Request, admin: AdminProfile = Depends(get_current_admin)) -> AdminProfile:
    """
    Enforces recent authentication for sensitive actions (code issuance, rotation, revocation, join approval/rejection).
    Verifies that the session's auth_time is within settings.sensitive_action_max_age_seconds.
    """
    auth_time = getattr(request.state, "auth_time", 0)
    now_epoch = int(datetime.now(timezone.utc).timestamp())
    if (now_epoch - auth_time) > settings.sensitive_action_max_age_seconds:
        raise UnauthenticatedException("보안 작업을 수행하기 위한 최근 인증이 만료되었습니다. 다시 로그인해 주세요.")
    return admin

def require_permission(required_perm: str) -> Callable[[AdminProfile], AdminProfile]:
    """Dependency factory checking that the authenticated admin has the required permission."""
    def _checker(admin: AdminProfile = Depends(get_current_admin)) -> AdminProfile:
        if required_perm not in admin.permissions:
            raise AdminForbiddenException(f"필요한 관리자 권한({required_perm})이 없습니다.")
        return admin
    return _checker
