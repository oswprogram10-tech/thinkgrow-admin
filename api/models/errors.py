from typing import Any, Dict, Optional
from pydantic import BaseModel

class ErrorResponse(BaseModel):
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None
    retryable: Optional[bool] = False

class AdminAppException(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: Optional[Dict[str, Any]] = None,
        retryable: bool = False,
    ):
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details
        self.retryable = retryable
        super().__init__(message)

class UnauthenticatedException(AdminAppException):
    def __init__(self, message: str = "인증 세션이 없거나 유효하지 않습니다. 다시 로그인해 주세요."):
        super().__init__(
            code="UNAUTHENTICATED",
            message=message,
            status_code=401,
            retryable=False,
        )

class SessionExpiredException(AdminAppException):
    def __init__(self, message: str = "관리자 세션이 만료되었습니다. 다시 로그인해 주세요."):
        super().__init__(
            code="SESSION_EXPIRED",
            message=message,
            status_code=401,
            retryable=False,
        )

class SessionRevokedException(AdminAppException):
    def __init__(self, message: str = "해당 관리자 세션은 이미 로그아웃되었거나 폐기되었습니다."):
        super().__init__(
            code="SESSION_REVOKED",
            message=message,
            status_code=401,
            retryable=False,
        )

class AdminNotActiveException(AdminAppException):
    def __init__(self, message: str = "관리자 계정이 비활성화 상태이거나 승인되지 않았습니다. 관리자 접근이 거절되었습니다."):
        super().__init__(
            code="ADMIN_NOT_ACTIVE",
            message=message,
            status_code=403,
            retryable=False,
        )

class AdminForbiddenException(AdminAppException):
    def __init__(self, message: str = "요청한 동작을 수행할 관리자 권한이 없습니다."):
        super().__init__(
            code="ADMIN_FORBIDDEN",
            message=message,
            status_code=403,
            retryable=False,
        )

class OriginMismatchException(AdminAppException):
    def __init__(self, message: str = "신뢰할 수 없는 Origin 요청입니다."):
        super().__init__(
            code="ORIGIN_MISMATCH",
            message=message,
            status_code=403,
            retryable=False,
        )

class CsrfInvalidException(AdminAppException):
    def __init__(self, message: str = "CSRF 토큰이 일치하지 않거나 누락되었습니다."):
        super().__init__(
            code="CSRF_INVALID",
            message=message,
            status_code=403,
            retryable=False,
        )

class InvalidRequestException(AdminAppException):
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            code="INVALID_REQUEST",
            message=message,
            status_code=400,
            details=details,
            retryable=False,
        )

class VersionConflictException(AdminAppException):
    def __init__(self, message: str = "데이터가 다른 작업에 의해 이미 변경되었습니다. 최신 상태를 새로고침 후 다시 시도해 주세요."):
        super().__init__(
            code="VERSION_CONFLICT",
            message=message,
            status_code=409,
            retryable=True,
        )

class ResourceNotFoundException(AdminAppException):
    def __init__(self, message: str = "요청한 대상을 찾을 수 없습니다."):
        super().__init__(
            code="NOT_FOUND",
            message=message,
            status_code=404,
            retryable=False,
        )

class SchoolNotFoundException(ResourceNotFoundException):
    def __init__(self, message: str = "학교를 찾을 수 없습니다."):
        super().__init__(message=message)

class ConflictException(AdminAppException):
    def __init__(self, message: str):
        super().__init__(
            code="CONFLICT",
            message=message,
            status_code=409,
            retryable=True,
        )
