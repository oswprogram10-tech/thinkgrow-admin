"""Authenticate the narrowly scoped teacher-service-to-admin API."""
from fastapi import HTTPException, Request

from api.config import settings


def require_teacher_application_service(request: Request) -> None:
    # Stage-5 tests run only against demo Firebase and loopback emulators.
    if settings.app_env == "test":
        return

    if not settings.teacher_app_service_account_email or not settings.admin_service_audience:
        raise HTTPException(status_code=503, detail="교사 가입 연동이 아직 구성되지 않았습니다.")
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="인증된 교사 서비스 호출이 필요합니다.")
    token = authorization[7:].strip()
    if not token or len(token) > 8192:
        raise HTTPException(status_code=401, detail="인증된 교사 서비스 호출이 필요합니다.")

    try:
        from google.auth.transport.requests import Request as GoogleRequest
        from google.oauth2 import id_token

        claims = id_token.verify_oauth2_token(token, GoogleRequest(), audience=settings.admin_service_audience)
    except Exception:
        raise HTTPException(status_code=401, detail="교사 서비스 인증을 확인할 수 없습니다.") from None
    if (claims.get("email") != settings.teacher_app_service_account_email
            or claims.get("email_verified") is not True or not claims.get("sub")):
        raise HTTPException(status_code=403, detail="허용된 교사 서비스가 아닙니다.")
