from typing import Optional
from fastapi import APIRouter, Depends, Query, Response, status
from api.auth.dependencies import get_current_admin, require_permission
from api.models.admin import AdminProfile
from api.models.errors import AdminAppException
from api.models.school import (
    SchoolCreateRequest,
    SchoolCreateResponse,
    SchoolListResponse,
    SchoolResponse,
    SchoolUpdateRequest,
)
from api.models.memberships import SchoolMemberListResponse, SchoolMemberResponse
from api.repositories.schools import create_school, get_school, list_schools, update_school
from api.repositories.memberships import list_school_members
from fastapi import HTTPException

router = APIRouter(prefix="/api/admin/schools", tags=["schools"])

class MemberDirectoryNotImplementedException(AdminAppException):
    def __init__(self):
        super().__init__(
            code="NOT_IMPLEMENTED",
            message="학교 구성원 디렉터리 기능은 4단계(교사 소속 연결 및 디렉터리) 구현 예정입니다.",
            status_code=501,
            retryable=False,
        )

@router.get("", response_model=SchoolListResponse)
def list_schools_endpoint(
    query: Optional[str] = Query(None, description="Normalized prefix search keyword"),
    search: Optional[str] = Query(None, description="Alias for query"),
    status: Optional[str] = Query(None, description="Filter by status: active, enrollment_closed, archived"),
    page_size: int = Query(20, ge=1, le=100),
    cursor: Optional[str] = Query(None, description="Opaque cursor token for bounded pagination"),
    admin: AdminProfile = Depends(require_permission("schools.read")),
):
    search_term = query or search
    items, total, next_cursor, has_more = list_schools(
        query=search_term,
        status=status,
        page_size=page_size,
        cursor=cursor,
    )
    return SchoolListResponse(
        schools=[SchoolResponse(**s) for s in items],
        total_count=total,
        page_size=page_size,
        next_cursor=next_cursor,
        has_more=has_more,
    )

@router.post("", response_model=SchoolCreateResponse, status_code=status.HTTP_201_CREATED)
def create_school_endpoint(
    body: SchoolCreateRequest,
    response: Response,
    admin: AdminProfile = Depends(require_permission("schools.write")),
):
    response.headers["Cache-Control"] = "no-store"
    created = create_school(
        admin_uid=admin.uid,
        name=body.name,
        region=body.region,
        institution_code=body.institution_code,
        request_id=body.request_id,
    )
    return SchoolCreateResponse(school=SchoolResponse(**created))

@router.get("/{school_id}", response_model=SchoolResponse)
def get_school_endpoint(
    school_id: str,
    admin: AdminProfile = Depends(require_permission("schools.read")),
):
    school = get_school(school_id)
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    return SchoolResponse(**school)

@router.patch("/{school_id}", response_model=SchoolResponse)
def update_school_endpoint(
    school_id: str,
    body: SchoolUpdateRequest,
    response: Response,
    admin: AdminProfile = Depends(require_permission("schools.write")),
):
    response.headers["Cache-Control"] = "no-store"
    updated = update_school(
        admin_uid=admin.uid,
        school_id=school_id,
        expected_revision=body.expected_revision,
        name=body.name,
        region=body.region,
        institution_code=body.institution_code,
        status=body.status,
    )
    return SchoolResponse(**updated)

@router.get("/{school_id}/members", response_model=SchoolMemberListResponse)
def get_school_members_endpoint(
    school_id: str,
    state: Optional[str] = Query(None, description="Membership status filter (active, suspended, legacy_unassigned)"),
    page_size: int = Query(20, ge=1, le=100, description="Page size (1..100)"),
    cursor: Optional[str] = Query(None, description="Cursor for pagination"),
    admin: AdminProfile = Depends(require_permission("schools.read")),
):
    members, total_count, next_cursor, has_more = list_school_members(
        school_id=school_id,
        state=state,
        page_size=page_size,
        cursor=cursor,
    )
    return SchoolMemberListResponse(
        members=[SchoolMemberResponse(**m) for m in members],
        total_count=total_count,
        page_size=page_size,
        next_cursor=next_cursor,
        has_more=has_more,
    )
