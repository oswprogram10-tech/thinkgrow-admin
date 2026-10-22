from typing import Optional
from fastapi import APIRouter, Depends, Query, Response, status
from api.auth.dependencies import require_permission, require_recent_auth
from api.models.admin import AdminProfile
from api.models.invite import (
    InviteIssueRequest,
    InviteIssueResponse,
    InviteListResponse,
    InviteResponse,
    InviteRevokeRequest,
    InviteRotateRequest,
)
from api.repositories.invites import (
    issue_invite,
    list_invites_for_school,
    revoke_invite,
    rotate_invite,
)

router = APIRouter(tags=["invites"])

@router.post("/api/admin/schools/{school_id}/invites", response_model=InviteIssueResponse, status_code=status.HTTP_201_CREATED)
def issue_invite_endpoint(
    school_id: str,
    body: InviteIssueRequest,
    response: Response,
    admin: AdminProfile = Depends(require_permission("invites.issue")),
    _recent = Depends(require_recent_auth),
):
    response.headers["Cache-Control"] = "no-store"
    invite_doc, raw_code = issue_invite(
        admin_uid=admin.uid,
        school_id=school_id,
        max_uses=body.max_uses,
        expires_days=body.expires_days,
        memo=body.memo,
        request_id=body.request_id,
    )
    return InviteIssueResponse(
        invite=InviteResponse(**invite_doc),
        code=raw_code,
    )

@router.get("/api/admin/schools/{school_id}/invites", response_model=InviteListResponse)
def list_invites_endpoint(
    school_id: str,
    page_size: int = Query(50, ge=1, le=100),
    cursor: Optional[str] = Query(None),
    admin: AdminProfile = Depends(require_permission("schools.read")),
):
    invites, total, next_cursor, has_more = list_invites_for_school(
        school_id=school_id,
        page_size=page_size,
        cursor=cursor,
    )
    return InviteListResponse(
        invites=[InviteResponse(**inv) for inv in invites],
        total_count=total,
        next_cursor=next_cursor,
        has_more=has_more,
    )

@router.post("/api/admin/invites/{invite_id}/revoke", response_model=InviteResponse)
def revoke_invite_endpoint(
    invite_id: str,
    body: InviteRevokeRequest,
    response: Response,
    admin: AdminProfile = Depends(require_permission("invites.revoke")),
    _recent = Depends(require_recent_auth),
):
    response.headers["Cache-Control"] = "no-store"
    updated = revoke_invite(
        admin_uid=admin.uid,
        invite_id=invite_id,
        expected_revision=body.expected_revision,
    )
    return InviteResponse(**updated)

@router.post("/api/admin/invites/{invite_id}/rotate", response_model=InviteIssueResponse, status_code=status.HTTP_201_CREATED)
def rotate_invite_endpoint(
    invite_id: str,
    body: InviteRotateRequest,
    response: Response,
    admin: AdminProfile = Depends(require_permission("invites.issue")),
    _recent = Depends(require_recent_auth),
):
    response.headers["Cache-Control"] = "no-store"
    new_doc, raw_code = rotate_invite(
        admin_uid=admin.uid,
        invite_id=invite_id,
        expected_revision=body.expected_revision,
        max_uses=body.max_uses,
        expires_days=body.expires_days,
        memo=body.memo,
        request_id=body.request_id,
    )
    return InviteIssueResponse(
        invite=InviteResponse(**new_doc),
        code=raw_code,
    )
