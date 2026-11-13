"""Platform-administrator review of teacher game submissions (permission ``games.review``).

Decisions (approve, reject, revoke) need a recent login and are audited here; the
classroom service keeps the submission record and its own audit log.
"""
from typing import Optional

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from api.auth.dependencies import require_permission, require_recent_auth
from api.integrations.game_review_service import game_review_request
from api.models.admin import AdminProfile
from api.repositories.audit import record_audit_event

router = APIRouter(prefix="/api/admin/game-reviews", tags=["game-reviews"])
PERMISSION = "games.review"


class ReasonRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)


@router.get("")
def list_game_reviews(response: Response, status: Optional[str] = "pending_review",
                      admin: AdminProfile = Depends(require_permission(PERMISSION))):
    response.headers["Cache-Control"] = "no-store"
    return game_review_request("list", admin.uid, status=status)


@router.get("/{submission_id}")
def get_game_review(submission_id: str, response: Response,
                    admin: AdminProfile = Depends(require_permission(PERMISSION))):
    response.headers["Cache-Control"] = "no-store"
    return game_review_request("get", admin.uid, submission_id=submission_id)


def _decide(action, submission_id, admin, reason=None):
    event = "game_submission." + action
    record_audit_event(admin.uid, event, "game_submission", submission_id, result="started")
    try:
        result = game_review_request(action, admin.uid, submission_id=submission_id, reason=reason)
    except Exception:
        record_audit_event(admin.uid, event, "game_submission", submission_id, result="failed")
        raise
    record_audit_event(admin.uid, event, "game_submission", submission_id,
                       after_summary={"status": result["submission"].get("status")}, result="success")
    return result


@router.post("/{submission_id}/approve")
def approve_game_review(submission_id: str, response: Response,
                        admin: AdminProfile = Depends(require_permission(PERMISSION)),
                        recent: AdminProfile = Depends(require_recent_auth)):
    response.headers["Cache-Control"] = "no-store"
    return _decide("approve", submission_id, admin)


@router.post("/{submission_id}/reject")
def reject_game_review(submission_id: str, body: ReasonRequest, response: Response,
                       admin: AdminProfile = Depends(require_permission(PERMISSION)),
                       recent: AdminProfile = Depends(require_recent_auth)):
    response.headers["Cache-Control"] = "no-store"
    return _decide("reject", submission_id, admin, body.reason.strip())


@router.post("/{submission_id}/revoke")
def revoke_game_review(submission_id: str, body: ReasonRequest, response: Response,
                       admin: AdminProfile = Depends(require_permission(PERMISSION)),
                       recent: AdminProfile = Depends(require_recent_auth)):
    response.headers["Cache-Control"] = "no-store"
    return _decide("revoke", submission_id, admin, body.reason.strip())
