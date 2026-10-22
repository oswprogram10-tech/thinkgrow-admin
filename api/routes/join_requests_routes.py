from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from api.auth.dependencies import require_permission, require_recent_auth
from api.models.admin import AdminProfile
from api.models.join_request import (
    JoinRequestApproveRequest,
    JoinRequestListResponse,
    JoinRequestRejectRequest,
    JoinRequestResponse,
    JoinRequestRevokeApprovalRequest,
)
from api.repositories.join_requests import (
    approve_join_request,
    get_join_request,
    list_join_requests,
    reject_join_request,
    revoke_approval,
)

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

@router.post("/{request_id}/approve", response_model=JoinRequestResponse)
def approve_join_request_endpoint(
    request_id: str,
    body: JoinRequestApproveRequest,
    response: Response,
    admin: AdminProfile = Depends(require_permission("join_requests.decide")),
    _recent = Depends(require_recent_auth),
):
    response.headers["Cache-Control"] = "no-store"
    updated = approve_join_request(
        admin_uid=admin.uid,
        request_id=request_id,
        expected_revision=body.expected_revision,
        approval_days=body.approval_days,
        request_id_op=body.request_id,
    )
    return JoinRequestResponse(**updated)

@router.post("/{request_id}/reject", response_model=JoinRequestResponse)
def reject_join_request_endpoint(
    request_id: str,
    body: JoinRequestRejectRequest,
    response: Response,
    admin: AdminProfile = Depends(require_permission("join_requests.decide")),
    _recent = Depends(require_recent_auth),
):
    response.headers["Cache-Control"] = "no-store"
    updated = reject_join_request(
        admin_uid=admin.uid,
        request_id=request_id,
        expected_revision=body.expected_revision,
        public_reason=body.public_reason,
        internal_note=body.internal_note,
    )
    return JoinRequestResponse(**updated)

@router.post("/{request_id}/revoke-approval", response_model=JoinRequestResponse)
def revoke_approval_endpoint(
    request_id: str,
    body: JoinRequestRevokeApprovalRequest,
    response: Response,
    admin: AdminProfile = Depends(require_permission("join_requests.decide")),
    _recent = Depends(require_recent_auth),
):
    response.headers["Cache-Control"] = "no-store"
    updated = revoke_approval(
        admin_uid=admin.uid,
        request_id=request_id,
        expected_revision=body.expected_revision,
    )
    return JoinRequestResponse(**updated)
