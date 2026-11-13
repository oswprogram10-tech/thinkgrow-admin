"""Read-only teacher sign-up requests for platform operators.

Approving, rejecting and revoking teacher sign-ups belongs to each school's
administrator (see ``school_admin_teacher_routes``). Operators can still read
the requests to support schools.
"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from api.auth.dependencies import require_permission
from api.models.admin import AdminProfile
from api.models.join_request import JoinRequestListResponse, JoinRequestResponse
from api.repositories.join_requests import get_join_request, list_join_requests

router = APIRouter(prefix="/api/admin/join-requests", tags=["join_requests"])

@router.get("", response_model=JoinRequestListResponse)
def list_join_requests_endpoint(
    school_id: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    from_date: Optional[str] = Query(None),
    to_date: Optional[str] = Query(None),
    page_size: int = Query(20, ge=1, le=100),
    cursor: Optional[str] = Query(None),
    admin: AdminProfile = Depends(require_permission("join_requests.read")),
):
    items, pending_cnt, total, next_cursor, has_more = list_join_requests(
        school_id=school_id,
        status=status,
        from_date=from_date,
        to_date=to_date,
        page_size=page_size,
        cursor=cursor,
    )
    return JoinRequestListResponse(
        requests=[JoinRequestResponse(**r) for r in items],
        pending_count=pending_cnt,
        total_count=total,
        page_size=page_size,
        next_cursor=next_cursor,
        has_more=has_more,
    )

@router.get("/{request_id}", response_model=JoinRequestResponse)
def get_join_request_endpoint(
    request_id: str,
    admin: AdminProfile = Depends(require_permission("join_requests.read")),
):
    item = get_join_request(request_id)
    if not item:
        raise HTTPException(status_code=404, detail="Join request not found")
    return JoinRequestResponse(**item)
