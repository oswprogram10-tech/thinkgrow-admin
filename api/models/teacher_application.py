from pydantic import BaseModel, Field


class InvitePreviewRequest(BaseModel):
    invite_code: str = Field(..., min_length=20, max_length=256)


class TeacherApplicationRequest(BaseModel):
    invite_code: str = Field(..., min_length=20, max_length=256)
    name: str = Field(..., min_length=1, max_length=80)
    email: str = Field(..., min_length=3, max_length=254)


class ApplicantCapabilityRequest(BaseModel):
    applicant_key: str = Field(..., min_length=32, max_length=128)


class RegistrationClaimRequest(ApplicantCapabilityRequest):
    email: str = Field(..., min_length=3, max_length=254)
    approval_revision: int = Field(..., ge=1)


class RegistrationCompleteRequest(ApplicantCapabilityRequest):
    claim_id: str = Field(..., min_length=64, max_length=64)
    teacher_id: str = Field(..., min_length=1, max_length=128)
    uid: str = Field(..., min_length=1, max_length=128)
    email: str = Field(..., min_length=3, max_length=254)


class RegistrationAuthCreatedRequest(ApplicantCapabilityRequest):
    claim_id: str = Field(..., min_length=64, max_length=64)
    uid: str = Field(..., min_length=1, max_length=128)
