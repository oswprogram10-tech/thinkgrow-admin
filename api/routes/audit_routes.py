from typing import Optional
from fastapi import APIRouter, Depends, Query
from api.auth.dependencies import require_permission
from api.models.admin import AdminProfile
from api.models.audit import AuditEventResponse, AuditListResponse
from api.repositories.audit import list_audit_events

router = APIRouter(prefix="/api/admin/audit-events", tags=["audit"])

@router.get("", response_model=AuditListResponse)
def list_audit_events_endpoint(
    action: Optional[str] = Query(None),
    target_type: Optional[str] = Query(None),
    target_id: Optional[str] = Query(None),
    admin_uid: Optional[str] = Query(None),
    page_size: int = Query(20, ge=1, le=100),
    cursor: Optional[str] = Query(None),
    admin: AdminProfile = Depends(require_permission("audit.read")),
):
    items, total, next_cursor, has_more = list_audit_events(
        action=action,
        target_type=target_type,
        target_id=target_id,
        admin_uid=admin_uid,
        page_size=page_size,
        cursor=cursor,
    )
    return AuditListResponse(
        events=[AuditEventResponse(**ev) for ev in items],
        total_count=total,
        page_size=page_size,
        next_cursor=next_cursor,
        has_more=has_more,
    )
