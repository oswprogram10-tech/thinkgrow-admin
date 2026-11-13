"""Platform-admin game review: permission, recent login, audit, and response filtering.

The classroom service is replaced by a synthetic function; no real submissions.
"""
import json
import time
from urllib.error import HTTPError

import pytest

from api.auth.security import hash_token
from api.config import settings
from api.integrations import game_review_service
from api.models.errors import AdminAppException
from api.routes import game_review_routes

REVIEWER = ["games.review"]


def row(**changes):
    data = {"id": "sub1", "title": "합성 게임", "version": "1.0.0", "category": "합성",
            "description": "", "status": "pending_review", "visibility": "public",
            "created_at": "2026-11-13T00:00:00+00:00", "updated_at": None, "reviewed_at": None,
            "rejection_reason": None, "revoked_at": None, "revoke_reason": None,
            "package_hash": "a" * 64, "package_bytes": 10, "unpacked_bytes": 10, "file_count": 2,
            "entry_file": "index.html", "signature_status": "not_present",
            "local_compat": {"compatible": True, "reasons": [], "rules": "local-1"},
            "marketplace_shared": False, "marketplace_share_id": None, "can_review": True}
    data.update(changes)
    return data


@pytest.fixture
def fake_service(monkeypatch):
    calls = []

    def fake(action, admin_uid, *, submission_id=None, status=None, reason=None):
        calls.append({"action": action, "admin_uid": admin_uid, "submission_id": submission_id,
                      "status": status, "reason": reason})
        if action == "list":
            return {"status": status or "pending_review", "submissions": [row()]}
        new_status = {"approve": "approved", "reject": "rejected", "revoke": "revoked"}.get(action, "pending_review")
        return {"submission": {**row(status=new_status), "package": {"files": []}}}

    monkeypatch.setattr(game_review_routes, "game_review_request", fake)
    return calls


def test_reviewer_lists_reads_and_decides_with_audit(make_admin_client, mock_db, fake_service):
    client = make_admin_client("game_reviewer", permissions=REVIEWER)
    listed = client.get("/api/admin/game-reviews?status=approved")
    assert listed.status_code == 200 and listed.json()["submissions"][0]["id"] == "sub1"
    assert fake_service[-1] == {"action": "list", "admin_uid": "game_reviewer", "submission_id": None,
                                "status": "approved", "reason": None}
    assert "no-store" in listed.headers["cache-control"]
    assert client.get("/api/admin/game-reviews/sub1").json()["submission"]["status"] == "pending_review"

    assert client.post("/api/admin/game-reviews/sub1/approve", json={}).json()["submission"]["status"] == "approved"
    assert client.post("/api/admin/game-reviews/sub1/reject", json={"reason": " 합성 사유 "}).status_code == 200
    assert fake_service[-1]["reason"] == "합성 사유"
    assert client.post("/api/admin/game-reviews/sub1/reject", json={"reason": ""}).status_code == 400
    assert client.post("/api/admin/game-reviews/sub1/revoke", json={"reason": "철회"}).status_code == 200

    events = [doc.to_dict() for doc in mock_db.collection("adminAuditLogs").stream()]
    actions = {(e["action"], e["result"]) for e in events}
    assert ("game_submission.approve", "success") in actions
    assert ("game_submission.reject", "success") in actions
    assert ("game_submission.revoke", "success") in actions
    assert all(e["admin_uid"] == "game_reviewer" for e in events if e["action"].startswith("game_submission."))


def test_other_admins_and_stale_logins_cannot_review(make_admin_client, mock_db, fake_service):
    other = make_admin_client("school_operator")  # default permissions lack games.review
    assert other.get("/api/admin/game-reviews").status_code == 403
    assert other.post("/api/admin/game-reviews/sub1/approve", json={}).status_code == 403

    reviewer = make_admin_client("game_reviewer", permissions=REVIEWER)
    reviewer.headers.pop("x-csrf-token")
    assert reviewer.post("/api/admin/game-reviews/sub1/approve", json={}).status_code == 403
    reviewer.headers["x-csrf-token"] = reviewer.csrf_token
    cookie = next(item.value for item in reviewer.cookies.jar if item.name == settings.cookie_name)
    mock_db.collection("adminSessions").document(hash_token(cookie)).update({"auth_time": int(time.time()) - 7200})
    assert reviewer.post("/api/admin/game-reviews/sub1/approve", json={}).status_code == 401
    assert not [c for c in fake_service if c["action"] == "approve"]


def test_failed_decision_is_audited_as_failed(make_admin_client, mock_db, monkeypatch):
    def refuse(action, admin_uid, **kwargs):
        raise AdminAppException("SUBMISSION_SELF_REVIEW_DENIED", "본인이 제출한 게임은 검토할 수 없습니다.", 403)

    monkeypatch.setattr(game_review_routes, "game_review_request", refuse)
    client = make_admin_client("game_reviewer", permissions=REVIEWER)
    result = client.post("/api/admin/game-reviews/sub1/approve", json={})
    assert result.status_code == 403 and result.json()["code"] == "SUBMISSION_SELF_REVIEW_DENIED"
    results = {e.to_dict()["result"] for e in mock_db.collection("adminAuditLogs").stream()
               if e.to_dict()["action"] == "game_submission.approve"}
    assert results == {"started", "failed"}


class FakeResponse:
    def __init__(self, data):
        self._data = json.dumps(data).encode("utf-8")

    def read(self, limit):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_bridge_sends_the_admin_uid_and_keeps_only_allowlisted_fields(monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "teacher_directory_url", "http://127.0.0.1:8080")
    monkeypatch.setattr(settings, "app_env", "development")

    def fake_urlopen(request, timeout):
        sent.append((request.full_url, json.loads(request.data)))
        detail = {**row(), "owner_id": "teacher-private", "reviewer_uid": "x",
                  "package": {"files": ["index.html"], "entry_preview": "<h1>", "storage_prefix": "secret/"}}
        return FakeResponse({"submissions": [detail]} if json.loads(request.data)["action"] == "list" else detail)

    monkeypatch.setattr(game_review_service, "urlopen", fake_urlopen)
    listed = game_review_service.game_review_request("list", "admin-1", status="bogus")
    assert sent[-1] == ("http://127.0.0.1:8080/api/internal/admin/game-reviews",
                        {"action": "list", "admin_uid": "admin-1", "status": "pending_review"})
    assert "owner_id" not in listed["submissions"][0] and "package" not in listed["submissions"][0]
    detail = game_review_service.game_review_request("reject", "admin-1", submission_id="sub1", reason="r")
    assert sent[-1][1] == {"action": "reject", "admin_uid": "admin-1", "submission_id": "sub1", "reason": "r"}
    assert "owner_id" not in detail["submission"] and "storage_prefix" not in detail["submission"]["package"]
    with pytest.raises(AdminAppException) as bad_id:
        game_review_service.game_review_request("get", "admin-1", submission_id="../x")
    assert bad_id.value.status_code == 404


def test_bridge_maps_known_errors_and_hides_the_rest(monkeypatch):
    monkeypatch.setattr(settings, "teacher_directory_url", "http://127.0.0.1:8080")
    monkeypatch.setattr(settings, "app_env", "development")

    def raising(code):
        def fake_urlopen(request, timeout):
            body = json.dumps({"code": code, "error": "upstream detail"}).encode("utf-8")
            raise HTTPError(request.full_url, 409, "x", {}, __import__("io").BytesIO(body))
        return fake_urlopen

    monkeypatch.setattr(game_review_service, "urlopen", raising("SUBMISSION_NOT_PENDING"))
    with pytest.raises(AdminAppException) as known:
        game_review_service.game_review_request("approve", "admin-1", submission_id="sub1")
    assert known.value.code == "SUBMISSION_NOT_PENDING"
    monkeypatch.setattr(game_review_service, "urlopen", raising("SOMETHING_INTERNAL"))
    with pytest.raises(AdminAppException) as hidden:
        game_review_service.game_review_request("approve", "admin-1", submission_id="sub1")
    assert hidden.value.code == "GAME_REVIEW_SERVICE_UNAVAILABLE"
    monkeypatch.setattr(settings, "teacher_directory_url", "http://evil.example.invalid")
    with pytest.raises(AdminAppException):
        game_review_service.game_review_request("list", "admin-1")
