from fastapi import APIRouter
from api.config import settings

router = APIRouter(tags=["health"])

@router.get("/health")
@router.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "app_env": settings.app_env,
        "firebase_project_id": settings.firebase_project_id,
        "cookie_secure": settings.cookie_secure,
    }
