from typing import List, Optional
from pydantic import BaseModel, Field

class SchoolMemberResponse(BaseModel):
    teacher_id: str
    school_id: str
    state: str
    display_name: Optional[str] = None
    masked_email: Optional[str] = None
    joined_at: str
    revision: int

class SchoolMemberListResponse(BaseModel):
    members: List[SchoolMemberResponse]
    total_count: int
    page_size: int
    next_cursor: Optional[str] = None
    has_more: bool

class MembershipLinkPreviewRequest(BaseModel):
    teacher_id: str = Field(..., min_length=1, max_length=128, description="Target teacher app_user_id")
    school_id: str = Field(..., min_length=16, max_length=64, description="Target school ID")

class MembershipLinkPreviewResponse(BaseModel):
    teacher_id: str
    teacher_name: str
    masked_email: str
    school_id: str
    school_name: str
    current_state: str
    current_school_id: Optional[str] = None
    target_state: str = "active"
    preview_token: str
    preview_hash: str
    expected_revision: int
    expires_at: str

class MembershipLinkCommitRequest(BaseModel):
    request_id: str = Field(..., min_length=10, max_length=128, description="Client idempotency key")
    teacher_id: str = Field(..., min_length=1, max_length=128, description="Target teacher app_user_id")
    school_id: str = Field(..., min_length=16, max_length=64, description="Target school ID")
    preview_token: str = Field(..., min_length=10, description="Preview token returned by preview endpoint")
    expected_revision: int = Field(..., ge=0, description="Expected revision from preview")

class MembershipLinkCommitResponse(BaseModel):
    success: bool = True
    membership: SchoolMemberResponse
    teacher_app_synced: bool = True
    teacher_app_error: Optional[str] = None
    teacher_app_error_code: Optional[str] = None

class MembershipLinkSyncRequest(BaseModel):
    request_id: str = Field(..., min_length=10, max_length=128, description="Client idempotency key")
    teacher_id: str = Field(..., min_length=1, max_length=128, description="Target teacher app_user_id")
    school_id: str = Field(..., min_length=16, max_length=64, description="Target school ID")

class MembershipLinkSyncResponse(BaseModel):
    success: bool = True
    teacher_app_synced: bool = True
    membership: SchoolMemberResponse
