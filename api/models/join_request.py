from typing import List, Optional
from pydantic import BaseModel, Field

class JoinRequestApproveRequest(BaseModel):
    expected_revision: int = Field(..., ge=1)
    approval_days: int = Field(7, ge=1, le=30)
    request_id: Optional[str] = Field(None, max_length=128)

class JoinRequestRejectRequest(BaseModel):
    expected_revision: int = Field(..., ge=1)
    public_reason: Optional[str] = Field(None, max_length=500)
    internal_note: Optional[str] = Field(None, max_length=2000)

class JoinRequestRevokeApprovalRequest(BaseModel):
    expected_revision: int = Field(..., ge=1)

class JoinRequestResponse(BaseModel):
    schema_version: int = 1
    request_id: str
    school_id: str
    school_name: Optional[str] = None
    invite_id: str
    invite_generation: int
    name: str
    email: str
    status: str
    request_expires_at: str
    approval_expires_at: Optional[str] = None
    approval_revision: Optional[int] = None
    decided_by_admin_uid: Optional[str] = None
    decided_at: Optional[str] = None
    public_reason: Optional[str] = None
    internal_note: Optional[str] = None
    capacity_reserved: bool = False
    completed_teacher_id: Optional[str] = None
    revision: int
    created_at: str
    updated_at: str

class JoinRequestListResponse(BaseModel):
    requests: List[JoinRequestResponse]
    pending_count: int
    total_count: int
    page_size: int = 20
    next_cursor: Optional[str] = None
    has_more: bool = False
