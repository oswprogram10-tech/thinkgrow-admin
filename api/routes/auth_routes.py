from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, Request, Response
from api.config import settings
from api.models.admin import AdminProfile, LogoutResponse, SessionCreateRequest, SessionResponse
from api.models.errors import (
    AdminNotActiveException,
    OriginMismatchException,
    UnauthenticatedException,
)
from api.auth.dependencies import get_current_admin
from api.auth.firebase_auth import verify_firebase_id_token
from api.auth.security import (
    derive_csrf_token,
    generate_secure_token,
    hash_token,
    is_origin_allowed,
)
from api.repositories.admin_sessions import (
    create_admin_session,
    revoke_admin_session,
)
from api.repositories.admin_users import get_admin_user

router = APIRouter(prefix="/api/admin", tags=["admin-auth"])

@router.post("/session", response_model=SessionResponse)
def create_session(payload: SessionCreateRequest, request: Request, response: Response):
    """
    Exchanges a Firebase Auth ID Token for an authoritative admin session cookie and CSRF token.
    Enforces:
      1. Origin verification
      2. Firebase ID token cryptographic verification (check_revoked=True)
      3. Recent login check (auth_time verification against recent_login_max_age_seconds)
      4. Authoritative admin registration in adminUsers/{uid} (active == True)
      5. Issue of host-only __session cookie and multi-tab safe derived CSRF token.
    """
    origin = request.headers.get("origin")
    if not is_origin_allowed(origin, settings.allowed_origins):
        raise OriginMismatchException(f"허용되지 않은 Origin({origin})에서의 세션 발급 요청입니다.")

    # 1. Verify Firebase ID token
    decoded_token = verify_firebase_id_token(payload.id_token, check_revoked=True)
    uid = decoded_token.get("uid")
    if not uid:
        raise UnauthenticatedException("유효하지 않은 사용자 토큰입니다.")

    # 2. Strict recent authentication check (R02, Plan Section 7.1)
    auth_time = decoded_token.get("auth_time")
    if auth_time is None:
        raise UnauthenticatedException("인증 시각(auth_time)이 누락된 토큰입니다.")

    now_epoch = int(datetime.now(timezone.utc).timestamp())
    age = now_epoch - auth_time
    if age > settings.recent_login_max_age_seconds:
        raise UnauthenticatedException("최근 로그인 정보가 만료되었습니다. 다시 로그인해 주세요.")
    if age < -60: # Clock skew tolerance of 60s
        raise UnauthenticatedException("유효하지 않은 미래 인증 시각입니다.")

    # 3. Authoritative admin record check
    admin_record = get_admin_user(uid)
    if not admin_record:
        raise AdminNotActiveException("등록된 관리자 명부에 존재하지 않는 계정입니다. 교사/학생 계정은 관리자 로그인이 불가합니다.")

    if not admin_record.get("active", False):
        raise AdminNotActiveException("해당 관리자 계정은 비활성화 상태입니다.")

    # 4. Generate secure session token and multi-tab safe derived CSRF token (R03)
    raw_session_token = generate_secure_token(32)
    raw_csrf_token = derive_csrf_token(raw_session_token)

    session_hash = hash_token(raw_session_token)
    csrf_hash = hash_token(raw_csrf_token)

    expires_at = datetime.now(timezone.utc) + timedelta(seconds=settings.session_max_age_seconds)

    # Persist session with auth_time
    create_admin_session(
        uid=uid,
        session_hash=session_hash,
        csrf_hash=csrf_hash,
        auth_time=auth_time,
        expires_at=expires_at,
    )

    # Set __session cookie (Host-only: domain is None)
    response.set_cookie(
        key=settings.cookie_name,
        value=raw_session_token,
        max_age=settings.session_max_age_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_same_site,
        path=settings.cookie_path,
        domain=settings.cookie_domain,
    )

    admin_profile = AdminProfile(
        uid=uid,
        email=admin_record.get("email", decoded_token.get("email", "")),
        permissions=admin_record.get("permissions", []),
    )

    return SessionResponse(admin=admin_profile, csrf_token=raw_csrf_token)

@router.get("/session", response_model=SessionResponse)
def get_session(request: Request, admin: AdminProfile = Depends(get_current_admin)):
    """
    Returns current authenticated administrator profile and the stable derived session CSRF token.
    Safe for multiple concurrent browser tabs (R03).
    """
    raw_session_token = getattr(request.state, "raw_session_token", "")
    raw_csrf_token = derive_csrf_token(raw_session_token) if raw_session_token else ""

    return SessionResponse(admin=admin, csrf_token=raw_csrf_token)

@router.post("/logout", response_model=LogoutResponse)
def logout(request: Request, response: Response, admin: AdminProfile = Depends(get_current_admin)):
    """
    Revokes the current administrative session in adminSessions and clears the __session cookie.
    Requires valid CSRF and Origin verification.
    """
    session_hash = getattr(request.state, "session_hash", None)
    if session_hash:
        revoke_admin_session(session_hash)

    # Clear cookie
    response.delete_cookie(
        key=settings.cookie_name,
        path=settings.cookie_path,
        domain=settings.cookie_domain,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_same_site,
    )

    return LogoutResponse(success=True)
