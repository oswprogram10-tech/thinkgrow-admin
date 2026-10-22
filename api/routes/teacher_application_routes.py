from fastapi import APIRouter, Depends

from api.auth.internal_service import require_teacher_application_service
from api.models.teacher_application import (
    ApplicantCapabilityRequest,
    InvitePreviewRequest,
    RegistrationAuthCreatedRequest,
    RegistrationClaimRequest,
    RegistrationCompleteRequest,
    TeacherApplicationRequest,
)
from api.repositories.teacher_applications import (
    claim_teacher_registration,
    complete_teacher_registration,
    create_teacher_application,
    get_teacher_application_status,
    mark_teacher_auth_created,
    preview_teacher_invite,
    withdraw_teacher_application,
)

router = APIRouter(prefix="/api/internal/teacher-applications", tags=["teacher-applications"],
                   dependencies=[Depends(require_teacher_application_service)])


@router.post("/preview")
def preview_invite(body: InvitePreviewRequest):
    return preview_teacher_invite(body.invite_code)


@router.post("")
def submit_application(body: TeacherApplicationRequest):
    return create_teacher_application(body.invite_code, body.name, body.email)


@router.post("/{request_id}/status")
def application_status(request_id: str, body: ApplicantCapabilityRequest):
    return get_teacher_application_status(request_id, body.applicant_key)


@router.post("/{request_id}/withdraw")
def withdraw_application(request_id: str, body: ApplicantCapabilityRequest):
    return withdraw_teacher_application(request_id, body.applicant_key)


@router.post("/{request_id}/claim")
def claim_registration(request_id: str, body: RegistrationClaimRequest):
    return claim_teacher_registration(request_id, body.applicant_key, body.email, body.approval_revision)


@router.post("/{request_id}/complete")
def complete_registration(request_id: str, body: RegistrationCompleteRequest):
    return complete_teacher_registration(request_id, body.applicant_key, body.claim_id,
                                         body.teacher_id, body.uid, body.email)


@router.post("/{request_id}/auth-created")
def mark_auth_created(request_id: str, body: RegistrationAuthCreatedRequest):
    return mark_teacher_auth_created(request_id, body.applicant_key, body.claim_id, body.uid)
