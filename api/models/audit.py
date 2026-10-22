from typing import Any, Dict, List, Optional
from pydantic import BaseModel

class AuditEventResponse(BaseModel):
    schema_version: int = 1
    event_id: str
    admin_uid: str
    action: str
    target_type: str
    target_id: str
    before_summary: Optional[Dict[str, Any]] = None
    after_summary: Optional[Dict[str, Any]] = None
    result: str
    request_id: Optional[str] = None
    timestamp: str

class AuditListResponse(BaseModel):
    events: List[AuditEventResponse]
    total_count: int
    page_size: int = 20
    next_cursor: Optional[str] = None
    has_more: bool = False
