"""Teacher sign-up decisions and teacher suspension made by a school administrator.

The classroom (teacher) service authenticates the school administrator and
calls these routes with its service identity. Platform operators no longer
approve teachers; they approve schools and school administrators instead.
Every call names the school, and a request or membership of any other school is
answered as not found.
"""
import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.auth.internal_service import require_teacher_application_service
from api.models.errors import AdminAppException
from api.models.join_request import JoinRequestResponse
from api.repositories.audit import record_audit_event
from api.firebase_init import get_firestore_client
from api.repositories.firestore import run_in_transaction
from api.repositories.join_requests import (
    approve_join_request,
    get_join_request,
    list_join_requests,
    reject_join_request,
    revoke_approval,
)
from api.repositories.schools import get_school

router = APIRouter(prefix="/api/internal/school-admin", tags=["school-admin-teachers"],
                   dependencies=[Depends(require_teacher_application_service)])

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
LIST_STATUSES = ("pending", "approved", "rejected", "revoked", "completed")
OPERATING_STATES = ("active", "enrollment_closed")


class SchoolAdminActor(BaseModel):
    school_id: str = Field(min_length=1, max_length=128)
    school_admin_id: str = Field(min_length=1, max_length=128)


class ListRequest(SchoolAdminActor):
    status: Optional[str] = Field(None, max_length=32)


class DecisionRequest(SchoolAdminActor):
    expected_revision: int = Field(..., ge=1)
    approval_days: int = Field(7, ge=1, le=30)


class RejectRequest(SchoolAdminActor):
    expected_revision: int = Field(..., ge=1)
    public_reason: Optional[str] = Field(None, max_length=500)


def _decider(body: SchoolAdminActor) -> str:
    if not SAFE_ID.fullmatch(body.school_id) or not SAFE_ID.fullmatch(body.school_admin_id):
        raise HTTPException(status_code=404, detail="학교를 찾을 수 없습니다.")
    school = get_school(body.school_id)
    if not school:
        raise HTTPException(status_code=404, detail="학교를 찾을 수 없습니다.")
    if school.get("status") not in OPERATING_STATES:
        raise AdminAppException("SCHOOL_NOT_ACTIVE", "운영 중인 학교만 교사 가입을 처리할 수 있습니다.", 409)
    return "school_admin:" + body.school_admin_id


def _own_request(request_id: str, school_id: str):
    if not SAFE_ID.fullmatch(request_id):
        raise HTTPException(status_code=404, detail="가입 신청을 찾을 수 없습니다.")
    item = get_join_request(request_id)
    if not item or item.get("school_id") != school_id:
        raise HTTPException(status_code=404, detail="가입 신청을 찾을 수 없습니다.")
    return item


def _view(item):
    data = JoinRequestResponse(**item).model_dump()
    data.pop("internal_note", None)
    return data


@router.post("/join-requests/list")
def list_requests(body: ListRequest):
    _decider(body)
    status = body.status if body.status in LIST_STATUSES else "pending"
    items, pending_count, _total, _cursor, has_more = list_join_requests(
        school_id=body.school_id, status=status, page_size=100)
    return {"status": status, "pending_count": pending_count, "has_more": has_more,
            "requests": [_view(item) for item in items]}


@router.post("/join-requests/{request_id}/approve")
def approve(request_id: str, body: DecisionRequest):
    decider = _decider(body)
    _own_request(request_id, body.school_id)
    return _view(approve_join_request(admin_uid=decider, request_id=request_id,
                                      expected_revision=body.expected_revision,
                                      approval_days=body.approval_days))


@router.post("/join-requests/{request_id}/reject")
def reject(request_id: str, body: RejectRequest):
    decider = _decider(body)
    _own_request(request_id, body.school_id)
    return _view(reject_join_request(admin_uid=decider, request_id=request_id,
                                     expected_revision=body.expected_revision,
                                     public_reason=body.public_reason))


@router.post("/join-requests/{request_id}/revoke-approval")
def revoke(request_id: str, body: DecisionRequest):
    decider = _decider(body)
    _own_request(request_id, body.school_id)
    return _view(revoke_approval(admin_uid=decider, request_id=request_id,
                                 expected_revision=body.expected_revision))


@router.post("/teachers/{teacher_id}/suspend")
def suspend_teacher(teacher_id: str, body: SchoolAdminActor):
    """Mark the registry membership suspended. Classes and records are kept."""
    decider = _decider(body)
    if not SAFE_ID.fullmatch(teacher_id):
        raise HTTPException(status_code=404, detail="교사 소속을 찾을 수 없습니다.")
    db = get_firestore_client()
    now_iso = datetime.now(timezone.utc).isoformat()

    def _txn(transaction):
        ref = db.collection("schoolMemberships").document(teacher_id)
        snap = ref.get(transaction=transaction)
        current = snap.to_dict() if snap.exists else None
        if not current or current.get("school_id") != body.school_id:
            raise HTTPException(status_code=404, detail="교사 소속을 찾을 수 없습니다.")
        if current.get("state") == "suspended":
            return current
        updated = dict(current)
        updated.update({"state": "suspended", "suspended_at": now_iso,
                        "suspended_by": decider, "updated_at": now_iso,
                        "revision": int(current.get("revision") or 1) + 1})
        transaction.set(ref, updated)
        record_audit_event(
            admin_uid=decider, action="memberships.suspend", target_type="school_membership",
            target_id=teacher_id,
            before_summary={"state": current.get("state"), "school_id": body.school_id},
            after_summary={"state": "suspended", "school_id": body.school_id},
            result="success", transaction=transaction)
        return updated

    updated = run_in_transaction(db, _txn)
    return {"teacher_id": teacher_id, "school_id": body.school_id, "state": updated.get("state")}


@router.post("/teachers/{teacher_id}/reactivate")
def reactivate_teacher(teacher_id: str, body: SchoolAdminActor):
    """Restore a membership the school suspended. Repeating it changes nothing."""
    decider = _decider(body)
    if not SAFE_ID.fullmatch(teacher_id):
        raise HTTPException(status_code=404, detail="교사 소속을 찾을 수 없습니다.")
    db = get_firestore_client()
    now_iso = datetime.now(timezone.utc).isoformat()

    def _txn(transaction):
        ref = db.collection("schoolMemberships").document(teacher_id)
        snap = ref.get(transaction=transaction)
        current = snap.to_dict() if snap.exists else None
        if not current or current.get("school_id") != body.school_id:
            raise HTTPException(status_code=404, detail="교사 소속을 찾을 수 없습니다.")
        if current.get("state") == "active":
            return current
        if current.get("state") != "suspended":
            raise HTTPException(status_code=409, detail="정지된 교사 소속만 다시 활성화할 수 있습니다.")
        updated = dict(current)
        updated.update({"state": "active", "reactivated_at": now_iso,
                        "reactivated_by": decider, "updated_at": now_iso,
                        "revision": int(current.get("revision") or 1) + 1})
        transaction.set(ref, updated)
        record_audit_event(
            admin_uid=decider, action="memberships.reactivate", target_type="school_membership",
            target_id=teacher_id,
            before_summary={"state": "suspended", "school_id": body.school_id},
            after_summary={"state": "active", "school_id": body.school_id},
            result="success", transaction=transaction)
        return updated

    updated = run_in_transaction(db, _txn)
    return {"teacher_id": teacher_id, "school_id": body.school_id, "state": updated.get("state")}
