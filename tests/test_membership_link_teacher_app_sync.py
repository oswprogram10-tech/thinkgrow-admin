import io
import json
import time
from urllib.error import HTTPError, URLError

import pytest
from google.oauth2 import id_token

import api.integrations.teacher_directory as directory
import api.repositories.memberships as memberships
from api.config import settings
from api.models.errors import AdminAppException
from api.repositories.memberships import generate_preview_token
from tests.test_membership_links_api import setup_test_entities


def _commit_for(client, school_id, teacher_id, request_id="req_sync_0001"):
    preview = client.post("/api/admin/membership-links/preview",
                          json={"teacher_id": teacher_id, "school_id": school_id}).json()
    return client.post("/api/admin/membership-links/commit", json={
        "request_id": request_id, "teacher_id": teacher_id, "school_id": school_id,
        "preview_token": preview["preview_token"],
        "expected_revision": preview["expected_revision"],
    })


def _commit(client, mock_db, request_id="req_sync_0001"):
    school_id, teacher_id, _ = setup_test_entities(mock_db, client)
    return _commit_for(client, school_id, teacher_id, request_id), school_id, teacher_id


def _sync_audits(mock_db):
    return [a for a in mock_db.collection("adminAuditLogs")._docs.values()
            if a.get("action") == "membership.teacher_app_sync"]


@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(memberships, "project_teacher_membership",
                        lambda teacher_id, **kw: seen.append((teacher_id, kw)) or {})
    return seen


def test_commit_projects_once_with_registry_values(authed_client, mock_db, calls):
    res, school_id, teacher_id = _commit(authed_client, mock_db)
    assert res.status_code == 200
    body = res.json()
    assert body["teacher_app_synced"] is True
    assert body["teacher_app_error"] is None and body["teacher_app_error_code"] is None
    membership = mock_db.collection("schoolMemberships").document(teacher_id).get().to_dict()
    assert calls == [(teacher_id, {
        "school_id": school_id, "school_name": "성동중학교",
        "joined_at": membership["joined_at"], "revision": 1,
    })]
    audits = _sync_audits(mock_db)
    assert len(audits) == 1 and audits[0]["result"] == "success"


def test_projection_failure_keeps_registry_and_reports(authed_client, mock_db, monkeypatch):
    def fail(teacher_id, **kw):
        raise AdminAppException(code="TEACHER_APP_SYNC_FAILED", message=directory.TEACHER_APP_SYNC_MESSAGE,
                                status_code=502, retryable=True)
    monkeypatch.setattr(memberships, "project_teacher_membership", fail)
    res, _, teacher_id = _commit(authed_client, mock_db)
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert body["teacher_app_synced"] is False
    assert body["teacher_app_error_code"] == "TEACHER_APP_SYNC_FAILED"
    assert "교사 앱에 다시 반영" in body["teacher_app_error"]
    doc = mock_db.collection("schoolMemberships").document(teacher_id).get().to_dict()
    assert doc["state"] == "active"
    audits = _sync_audits(mock_db)
    assert len(audits) == 1 and audits[0]["result"] == "failure"
    dump = json.dumps(audits[0], ensure_ascii=False)
    assert "박선생" not in dump and "teacher.park" not in dump


def test_unexpected_projection_error_is_reported_not_raised(authed_client, mock_db, monkeypatch):
    def boom(teacher_id, **kw):
        raise RuntimeError("boom")
    monkeypatch.setattr(memberships, "project_teacher_membership", boom)
    res, _, _ = _commit(authed_client, mock_db)
    assert res.status_code == 200
    assert res.json()["teacher_app_error_code"] == "TEACHER_APP_SYNC_FAILED"


def test_idempotent_replay_projects_again(authed_client, mock_db, calls):
    res, school_id, teacher_id = _commit(authed_client, mock_db)
    assert res.status_code == 200 and len(calls) == 1
    token, _ = generate_preview_token(teacher_id, school_id, 0, int(time.time()) + 600)
    replay = authed_client.post("/api/admin/membership-links/commit", json={
        "request_id": "req_sync_0001", "teacher_id": teacher_id, "school_id": school_id,
        "preview_token": token, "expected_revision": 0,
    })
    assert replay.status_code == 200
    assert replay.json()["membership"]["revision"] == 1
    assert len(calls) == 2
    assert calls[1][1]["school_name"] == "성동중학교"
    assert calls[1][1]["revision"] == 1


def test_sync_endpoint_success(authed_client, mock_db, calls):
    _, school_id, teacher_id = _commit(authed_client, mock_db)
    calls.clear()
    res = authed_client.post("/api/admin/membership-links/sync", json={
        "request_id": "req_resync_01", "teacher_id": teacher_id, "school_id": school_id})
    assert res.status_code == 200
    assert "no-store" in res.headers["cache-control"]
    body = res.json()
    assert body["success"] is True and body["teacher_app_synced"] is True
    assert body["membership"]["teacher_id"] == teacher_id
    assert len(calls) == 1 and calls[0][1]["school_name"] == "성동중학교"


def test_sync_endpoint_failure_is_raised(authed_client, mock_db, monkeypatch, calls):
    _, school_id, teacher_id = _commit(authed_client, mock_db)

    def fail(teacher_id, **kw):
        raise AdminAppException(code="TEACHER_ALREADY_AFFILIATED", message="이미 소속", status_code=409)
    monkeypatch.setattr(memberships, "project_teacher_membership", fail)
    res = authed_client.post("/api/admin/membership-links/sync", json={
        "request_id": "req_resync_02", "teacher_id": teacher_id, "school_id": school_id})
    assert res.status_code == 409
    assert res.json()["code"] == "TEACHER_ALREADY_AFFILIATED"


def test_sync_endpoint_requires_active_same_school(authed_client, mock_db, calls):
    school_id, teacher_id, _ = setup_test_entities(mock_db, authed_client)
    payload = {"request_id": "req_resync_03", "teacher_id": teacher_id, "school_id": school_id}
    res = authed_client.post("/api/admin/membership-links/sync", json=payload)
    assert (res.status_code, res.json()["code"]) == (409, "MEMBERSHIP_NOT_ACTIVE")

    assert _commit_for(authed_client, school_id, teacher_id).status_code == 200
    res = authed_client.post("/api/admin/membership-links/sync",
                             json=dict(payload, school_id="sch_other_school_0001"))
    assert (res.status_code, res.json()["code"]) == (409, "MEMBERSHIP_NOT_ACTIVE")

    mock_db.collection("schoolMemberships").document(teacher_id).update({"state": "suspended"})
    res = authed_client.post("/api/admin/membership-links/sync", json=payload)
    assert (res.status_code, res.json()["code"]) == (409, "MEMBERSHIP_NOT_ACTIVE")
    assert len(calls) == 1  # only the commit projected


def test_sync_endpoint_needs_permission_and_recent_login(
        make_admin_client, authed_client, mock_db, monkeypatch, calls):
    school_id, teacher_id, _ = setup_test_entities(mock_db, authed_client)
    _commit_for(authed_client, school_id, teacher_id)
    payload = {"request_id": "req_resync_04", "teacher_id": teacher_id, "school_id": school_id}
    reader = make_admin_client("admin_reader", permissions=["schools.read"])
    assert reader.post("/api/admin/membership-links/sync", json=payload).status_code == 403
    monkeypatch.setattr(settings, "sensitive_action_max_age_seconds", -1)
    assert authed_client.post("/api/admin/membership-links/sync", json=payload).status_code == 401


# --- project_teacher_membership itself -------------------------------------

class _Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, _limit):
        return self.payload


def _production(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "teacher_directory_url", "https://classroom.example.invalid")
    monkeypatch.setattr(settings, "teacher_directory_service_account_email",
                        "svc@example.iam.gserviceaccount.com")
    monkeypatch.setattr(id_token, "fetch_id_token", lambda request, audience: "synthetic-token")


_ARGS = dict(school_id="school_a", school_name="학교", joined_at="2026-11-26T00:00:00+00:00", revision=3)


def test_projection_posts_the_agreed_request(monkeypatch):
    _production(monkeypatch)
    seen = {}

    def open_request(request, timeout):
        seen.update(request=request, timeout=timeout)
        return _Response({"teacher_id": "t1", "school_id": "school_a", "school_name": "학교",
                          "state": "active", "updated": True})
    monkeypatch.setattr(directory, "urlopen", open_request)
    result = directory.project_teacher_membership("t1", **_ARGS)
    request = seen["request"]
    assert request.get_method() == "POST"
    assert request.full_url == "https://classroom.example.invalid/api/internal/admin/teachers/t1/membership"
    assert request.get_header("Authorization") == "Bearer synthetic-token"
    assert json.loads(request.data) == {"school_id": "school_a", "school_name": "학교",
                                        "joined_at": "2026-11-26T00:00:00+00:00", "revision": 3}
    assert seen["timeout"] == 10
    assert result["updated"] is True


@pytest.mark.parametrize("code", ["TEACHER_ALREADY_AFFILIATED", "TEACHER_INACTIVE", "SCHOOL_DATA_CONFLICT"])
def test_projection_conflict_code_is_passed_on(monkeypatch, code):
    _production(monkeypatch)
    body = json.dumps({"code": code, "error": "upstream text"}).encode()

    def fail(request, timeout):
        raise HTTPError(request.full_url, 409, "conflict", {}, io.BytesIO(body))
    monkeypatch.setattr(directory, "urlopen", fail)
    with pytest.raises(AdminAppException) as raised:
        directory.project_teacher_membership("t1", **_ARGS)
    assert (raised.value.code, raised.value.status_code, raised.value.retryable) == (code, 409, False)
    assert "upstream text" not in raised.value.message


@pytest.mark.parametrize("failure", [
    HTTPError("u", 503, "x", {}, io.BytesIO(b"{}")),
    HTTPError("u", 500, "x", {}, io.BytesIO(b"{}")),
    HTTPError("u", 404, "x", {}, io.BytesIO(b"{}")),
    HTTPError("u", 409, "x", {}, io.BytesIO(b'{"code":"OTHER"}')),
    URLError("down"),
    TimeoutError(),
])
def test_projection_other_failures_become_sync_failed(monkeypatch, failure):
    _production(monkeypatch)

    def fail(request, timeout):
        raise failure
    monkeypatch.setattr(directory, "urlopen", fail)
    with pytest.raises(AdminAppException) as raised:
        directory.project_teacher_membership("t1", **_ARGS)
    assert (raised.value.code, raised.value.status_code, raised.value.retryable) == (
        "TEACHER_APP_SYNC_FAILED", 502, True)


def test_projection_unset_url_in_production_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "teacher_directory_url", "")
    with pytest.raises(AdminAppException) as raised:
        directory.project_teacher_membership("t1", **_ARGS)
    assert raised.value.code == "TEACHER_APP_SYNC_FAILED"
