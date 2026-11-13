from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from api.config import settings
from api.firebase_init import ensure_firebase_initialized
from api.models.errors import AdminAppException
from api.routes import (
    audit_routes,
    auth_routes,
    future_routes,
    game_review_routes,
    health_routes,
    invites_routes,
    join_requests_routes,
    memberships_routes,
    schools_routes,
    school_admin_routes,
    school_admin_teacher_routes,
    school_application_routes,
    teacher_application_routes,
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure Firebase Admin is initialized at startup (R01)
    try:
        ensure_firebase_initialized()
    except Exception as e:
        # Non-fatal if emulators are not yet up during test collection
        pass
    yield

app = FastAPI(
    title="ThinkGrow School Admin API",
    version="1.0.0",
    docs_url="/docs" if settings.app_env != "production" else None,
    redoc_url=None,
    lifespan=lifespan,
)

# CORS configuration for cross-origin browser fetch in development
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

@app.middleware("http")
async def add_security_and_cache_headers(request: Request, call_next):
    response = await call_next(request)

    # All admin responses and auth endpoints MUST be non-cacheable
    if request.url.path.startswith("/api/admin") or request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
        response.headers["Pragma"] = "no-cache"

    # Mandatory security headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

    return response

@app.exception_handler(AdminAppException)
async def handle_admin_app_exception(request: Request, exc: AdminAppException):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.code,
            "message": exc.message,
            "details": exc.details,
            "retryable": exc.retryable,
        },
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            "Pragma": "no-cache",
        },
    )

@app.exception_handler(HTTPException)
async def handle_http_exception(request: Request, exc: HTTPException):
    code_map = {
        400: "INVALID_REQUEST",
        401: "UNAUTHENTICATED",
        403: "ADMIN_FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        503: "SERVICE_UNAVAILABLE",
    }
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": code_map.get(exc.status_code, "HTTP_ERROR"),
            "message": str(exc.detail),
            "retryable": exc.status_code in (409, 503),
        },
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            "Pragma": "no-cache",
        },
    )

@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError):
    """
    R05 Leak-Free Validation Error Handler:
    Strips raw inputs, sensitive field values, and context to prevent token/secret leakage.
    Only allows field path, sanitized error code, and safe message.
    """
    sanitized_errors = []
    for err in exc.errors():
        loc = [str(x) for x in err.get("loc", []) if x not in ("body",)]
        field_name = ".".join(loc) if loc else "request"
        sanitized_errors.append({
            "field": field_name,
            "code": err.get("type", "invalid"),
            "message": err.get("msg", "잘못된 입력 형식입니다."),
        })

    return JSONResponse(
        status_code=400,
        content={
            "code": "INVALID_REQUEST",
            "message": "요청 데이터 형식이 올바르지 않습니다.",
            "details": {"errors": sanitized_errors},
            "retryable": False,
        },
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            "Pragma": "no-cache",
        },
    )

@app.exception_handler(Exception)
async def handle_generic_exception(request: Request, exc: Exception):
    # Do not leak internal stack traces or secrets to response
    return JSONResponse(
        status_code=500,
        content={
            "code": "INTERNAL_ERROR",
            "message": "서버 내부 처리 중 오류가 발생했습니다.",
            "retryable": True,
        },
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, private",
            "Pragma": "no-cache",
        },
    )

# Register route modules
app.include_router(health_routes.router)
app.include_router(auth_routes.router)
app.include_router(schools_routes.router)
app.include_router(school_admin_routes.router)
app.include_router(school_admin_teacher_routes.router)
app.include_router(school_application_routes.router)
app.include_router(invites_routes.router)
app.include_router(join_requests_routes.router)
app.include_router(memberships_routes.router)
app.include_router(audit_routes.router)
app.include_router(game_review_routes.router)
app.include_router(future_routes.router)
app.include_router(teacher_application_routes.router)
