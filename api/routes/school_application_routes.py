"""School sign-up applications: submitted through the teacher service, decided by operators."""
import hashlib
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from api.auth.dependencies import require_permission, require_recent_auth
from api.auth.internal_service import require_teacher_application_service
from api.integrations.school_admin_directory import school_admin_request
from api.models.admin import AdminProfile
from api.models.errors import AdminAppException
from api.repositories.audit import record_audit_event
from api.repositories.school_applications import (
    STATUSES,
    attach_school,
    create_application,
    get_application,
    list_applications,
    mark_approved,
    reject_application,
)
from api.repositories.schools import create_school, get_school

router = APIRouter(tags=["school-applications"])
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,120}@[^@\s]{1,180}\.[^@\s]{1,60}$")
VIEW_FIELDS = ("application_id", "school_name", "region", "institution_code", "applicant_name",
               "applicant_email", "status", "school_id", "school_admin_id", "public_reason",
               "decided_at", "revision", "created_at")


class SchoolApplicationSubmit(BaseModel):
    school_name: str = Field(min_length=1, max_length=120)
    region: str = Field(min_length=1, max_length=80)
    applicant_name: str = Field(min_length=1, max_length=80)
    applicant_email: str = Field(min_length=3, max_length=254)
    institution_code: Optional[str] = Field(None, max_length=40)


class DecisionBody(BaseModel):
    expected_revision: int = Field(..., ge=1)


class RejectBody(DecisionBody):
    public_reason: Optional[str] = Field(None, max_length=500)


def _view(row):
    return {key: row.get(key) for key in VIEW_FIELDS}


def _pending(application_id: str, expected_revision: int):
    if not SAFE_ID.fullmatch(application_id):
        raise HTTPException(status_code=404, detail="학교 신청을 찾을 수 없습니다.")
    application = get_application(application_id)
    if not application:
        raise HTTPException(status_code=404, detail="학교 신청을 찾을 수 없습니다.")
    if application.get("status") != "pending":
        raise HTTPException(status_code=409, detail="검토 대기 중인 신청만 처리할 수 있습니다.")
    if application.get("revision") != expected_revision:
        raise HTTPException(status_code=409, detail="신청 내용이 바뀌었습니다. 새로 불러온 뒤 다시 처리해 주세요.")
    return application


@router.post("/api/internal/school-applications",
             dependencies=[Depends(require_teacher_application_service)])
def submit_school_application(body: SchoolApplicationSubmit):
    fields = [body.school_name.strip(), body.region.strip(), body.applicant_name.strip()]
    email = body.applicant_email.strip().casefold()
    if not all(fields) or not EMAIL_RE.fullmatch(email):
        raise AdminAppException("INVALID_REQUEST", "학교 이름·지역·신청자 이름·이메일을 확인해 주세요.", 400)
    created = create_application(*fields, email, institution_code=body.institution_code)
    return {"application_id": created["application_id"], "status": created["status"]}


@router.get("/api/admin/school-applications")
def list_school_applications(response: Response, status: str = Query("pending"),
                             admin: AdminProfile = Depends(require_permission("schools.read"))):
    response.headers["Cache-Control"] = "no-store"
    status = status if status in STATUSES else "pending"
    return {"status": status, "applications": [_view(row) for row in list_applications(status)]}


@router.post("/api/admin/school-applications/{application_id}/approve")
def approve_school_application(application_id: str, body: DecisionBody, response: Response,
                               admin: AdminProfile = Depends(require_permission("schools.write")),
                               recent: AdminProfile = Depends(require_recent_auth)):
    """Create the school, issue its school administrator, then mark approved.

    A retry after a failed account issuance reuses the school recorded on the
    application instead of creating another one.
    """
    response.headers["Cache-Control"] = "no-store"
    application = _pending(application_id, body.expected_revision)
    revision = body.expected_revision
    school_id = application.get("school_id")
    if school_id:
        school = get_school(school_id)
        if not school:
            raise HTTPException(status_code=409, detail="신청에 연결된 학교를 찾을 수 없습니다.")
    else:
        school = create_school(admin.uid, application["school_name"], application["region"],
                               institution_code=application.get("institution_code"))
        application = attach_school(application_id, revision, school["school_id"], admin.uid)
        revision = application["revision"]
        school_id = school["school_id"]
    if school.get("status") != "active":
        raise AdminAppException("SCHOOL_NOT_ACTIVE", "정상 운영 중인 학교에만 관리자를 지정할 수 있습니다.", 409)

    summary = {"email_sha256": hashlib.sha256(application["applicant_email"].encode("utf-8")).hexdigest(),
               "application_id": application_id}
    record_audit_event(admin.uid, "school_admin.assign", "school", school_id,
                       after_summary=summary, result="started")
    try:
        issued = school_admin_request({"action": "provision", "school_id": school_id,
                                       "school_name": school["name"],
                                       "name": application["applicant_name"],
                                       "email": application["applicant_email"],
                                       "send_setup_email": True})
    except Exception:
        record_audit_event(admin.uid, "school_admin.assign", "school", school_id,
                           after_summary=summary, result="failed")
        raise
    record_audit_event(admin.uid, "school_admin.assign", "school", school_id,
                       after_summary={**summary, "admin_id": issued.get("admin_id")}, result="success")
    approved = mark_approved(application_id, revision, issued.get("admin_id"), admin.uid)
    return {"application": _view(approved), "school_admin": issued}


@router.post("/api/admin/school-applications/{application_id}/reject")
def reject_school_application(application_id: str, body: RejectBody, response: Response,
                              admin: AdminProfile = Depends(require_permission("schools.write")),
                              recent: AdminProfile = Depends(require_recent_auth)):
    response.headers["Cache-Control"] = "no-store"
    application = _pending(application_id, body.expected_revision)
    if application.get("school_id"):
        raise HTTPException(status_code=409, detail="학교가 이미 만들어진 신청입니다. 승인을 다시 시도하거나 학교를 보관해 주세요.")
    reason = (body.public_reason or "").strip() or None
    return {"application": _view(reject_application(application_id, body.expected_revision, reason, admin.uid))}
