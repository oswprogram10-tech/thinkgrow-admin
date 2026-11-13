"""Operator-approved school-admin issuance; registry data stays authoritative."""
import hashlib
import re
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from api.auth.dependencies import require_permission, require_recent_auth
from api.auth.internal_service import require_teacher_application_service
from api.integrations.school_admin_directory import school_admin_request
from api.models.admin import AdminProfile
from api.models.errors import AdminAppException
from api.repositories.audit import record_audit_event
from api.repositories.schools import get_school

router = APIRouter(tags=["school-admins"])
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


class SchoolAdminAssignRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=3, max_length=254)


def _school(school_id, *, active=False):
    if not SAFE_ID.fullmatch(school_id):
        raise HTTPException(status_code=404, detail="학교를 찾을 수 없습니다.")
    school = get_school(school_id)
    if not school:
        raise HTTPException(status_code=404, detail="학교를 찾을 수 없습니다.")
    if active and school.get("status") != "active":
        raise AdminAppException("SCHOOL_NOT_ACTIVE", "정상 운영 중인 학교에만 관리자를 지정할 수 있습니다.", 409)
    return school


@router.get("/api/internal/schools/{school_id}/admin-status",
            dependencies=[Depends(require_teacher_application_service)])
def internal_school_admin_status(school_id: str):
    school = _school(school_id)
    return {"school_id": school_id, "status": school.get("status")}


@router.get("/api/admin/schools/{school_id}/school-admins")
def list_school_admins(school_id: str, response: Response,
                       admin: AdminProfile = Depends(require_permission("schools.write"))):
    _school(school_id)
    response.headers["Cache-Control"] = "no-store"
    return school_admin_request({"action": "list", "school_id": school_id})


@router.post("/api/admin/schools/{school_id}/school-admins")
def assign_school_admin(school_id: str, body: SchoolAdminAssignRequest, response: Response,
                        admin: AdminProfile = Depends(require_permission("schools.write")),
                        recent: AdminProfile = Depends(require_recent_auth)):
    school = _school(school_id, active=True)
    name, email = body.name.strip(), body.email.strip().casefold()
    if not name or not re.fullmatch(r"[^@\s]{1,120}@[^@\s]{1,180}", email):
        raise AdminAppException("INVALID_REQUEST", "이름과 이메일을 확인해 주세요.", 400)
    response.headers["Cache-Control"] = "no-store"
    summary = {"email_sha256": hashlib.sha256(email.encode("utf-8")).hexdigest()}
    record_audit_event(admin.uid, "school_admin.assign", "school", school_id,
                       after_summary=summary, result="started")
    try:
        result = school_admin_request({"action": "provision", "school_id": school_id,
                                       "school_name": school["name"], "name": name, "email": email,
                                       "send_setup_email": True})
    except Exception:
        record_audit_event(admin.uid, "school_admin.assign", "school", school_id,
                           after_summary=summary, result="failed")
        raise
    record_audit_event(admin.uid, "school_admin.assign", "school", school_id,
                       after_summary={**summary, "admin_id": result.get("admin_id")}, result="success")
    return result


@router.post("/api/admin/schools/{school_id}/school-admins/{admin_id}/deactivate")
def deactivate_school_admin(school_id: str, admin_id: str, response: Response,
                            admin: AdminProfile = Depends(require_permission("schools.write")),
                            recent: AdminProfile = Depends(require_recent_auth)):
    _school(school_id)
    if not SAFE_ID.fullmatch(admin_id):
        raise HTTPException(status_code=404, detail="관리자 계정을 찾을 수 없습니다.")
    response.headers["Cache-Control"] = "no-store"
    summary = {"admin_id": admin_id}
    record_audit_event(admin.uid, "school_admin.deactivate", "school", school_id,
                       after_summary=summary, result="started")
    try:
        result = school_admin_request({"action": "deactivate", "school_id": school_id,
                                       "admin_id": admin_id})
    except Exception:
        record_audit_event(admin.uid, "school_admin.deactivate", "school", school_id,
                           after_summary=summary, result="failed")
        raise
    record_audit_event(admin.uid, "school_admin.deactivate", "school", school_id,
                       after_summary=summary, result="success")
    return result
