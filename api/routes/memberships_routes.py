from fastapi import APIRouter, Depends, Response
from api.auth.dependencies import require_permission, require_recent_auth
from api.models.admin import AdminProfile
from api.models.memberships import (
    MembershipLinkCommitRequest,
    MembershipLinkCommitResponse,
    MembershipLinkPreviewRequest,
    MembershipLinkPreviewResponse,
    MembershipLinkSyncRequest,
    MembershipLinkSyncResponse,
    SchoolMemberResponse,
)
from api.repositories.memberships import (
    commit_membership_link, preview_membership_link, sync_membership_projection,
)

router = APIRouter(prefix="/api/admin/membership-links", tags=["membership-links"])

@router.post("/preview", response_model=MembershipLinkPreviewResponse)
def preview_membership_link_endpoint(
    body: MembershipLinkPreviewRequest,
    response: Response,
    admin: AdminProfile = Depends(require_permission("schools.write")),
):
    response.headers["Cache-Control"] = "no-store"
    preview_data = preview_membership_link(
        teacher_id=body.teacher_id,
        school_id=body.school_id,
    )
    return MembershipLinkPreviewResponse(**preview_data)

@router.post("/commit", response_model=MembershipLinkCommitResponse)
def commit_membership_link_endpoint(
    body: MembershipLinkCommitRequest,
    response: Response,
    admin: AdminProfile = Depends(require_permission("schools.write")),
    _recent: AdminProfile = Depends(require_recent_auth),
):
    response.headers["Cache-Control"] = "no-store"
    result = commit_membership_link(
        request_id=body.request_id,
        teacher_id=body.teacher_id,
        school_id=body.school_id,
        preview_token=body.preview_token,
        expected_revision=body.expected_revision,
        admin_uid=admin.uid,
    )
    sync_info = {k: result.pop(k) for k in
                 ("teacher_app_synced", "teacher_app_error", "teacher_app_error_code") if k in result}
    return MembershipLinkCommitResponse(
        success=True,
        membership=SchoolMemberResponse(**result),
        **sync_info,
    )

@router.post("/sync", response_model=MembershipLinkSyncResponse)
def sync_membership_link_endpoint(
    body: MembershipLinkSyncRequest,
    response: Response,
    admin: AdminProfile = Depends(require_permission("schools.write")),
    _recent: AdminProfile = Depends(require_recent_auth),
):
    response.headers["Cache-Control"] = "no-store"
    membership = sync_membership_projection(
        request_id=body.request_id,
        teacher_id=body.teacher_id,
        school_id=body.school_id,
        admin_uid=admin.uid,
    )
    return MembershipLinkSyncResponse(
        success=True,
        teacher_app_synced=True,
        membership=SchoolMemberResponse(**membership),
    )
