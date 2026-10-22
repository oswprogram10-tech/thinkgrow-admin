from typing import List, Optional
from pydantic import BaseModel, Field

class InviteIssueRequest(BaseModel):
    max_uses: int = Field(100, ge=1, le=10000)
    expires_days: int = Field(30, ge=1, le=365)
    memo: Optional[str] = Field(None, max_length=500)
    request_id: Optional[str] = Field(None, max_length=128)

class InviteRevokeRequest(BaseModel):
    expected_revision: int = Field(..., ge=1)

class InviteRotateRequest(BaseModel):
    expected_revision: int = Field(..., ge=1)
    max_uses: int = Field(100, ge=1, le=10000)
    expires_days: int = Field(30, ge=1, le=365)
    memo: Optional[str] = Field(None, max_length=500)
    request_id: Optional[str] = Field(None, max_length=128)

class InviteResponse(BaseModel):
    schema_version: int = 1
    invite_id: str
    school_id: str
    status: str
    expires_at: str
    max_uses: int
    successful_uses: int
    reserved_uses: int
    created_by_admin_uid: str
    generation: int
    revision: int
    memo: Optional[str] = None
    created_at: str
    updated_at: str

class InviteIssueResponse(BaseModel):
    invite: InviteResponse
    code: str = Field(..., description="Plaintext raw invite code. RETURNED AND SHOWN ONLY ONCE.")

class InviteListResponse(BaseModel):
    invites: List[InviteResponse]
    total_count: int = 0
    next_cursor: Optional[str] = None
    has_more: bool = False
