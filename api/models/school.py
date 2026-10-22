from typing import List, Optional
from pydantic import BaseModel, Field

class SchoolCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    region: str = Field(..., min_length=2, max_length=50)
    institution_code: Optional[str] = Field(None, max_length=50)
    request_id: Optional[str] = Field(None, max_length=128)

class SchoolUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    region: Optional[str] = Field(None, min_length=2, max_length=50)
    institution_code: Optional[str] = Field(None, max_length=50)
    status: Optional[str] = Field(None, pattern="^(active|enrollment_closed|archived)$")
    expected_revision: int = Field(..., ge=1)

class SchoolResponse(BaseModel):
    schema_version: int = 1
    school_id: str
    name: str
    name_key: str
    region: str
    institution_code: Optional[str] = None
    status: str
    created_at: str
    updated_at: str
    revision: int

class SchoolCreateResponse(BaseModel):
    school: SchoolResponse

class SchoolListResponse(BaseModel):
    schools: List[SchoolResponse]
    total_count: int
    page_size: int = 20
    next_cursor: Optional[str] = None
    has_more: bool = False
