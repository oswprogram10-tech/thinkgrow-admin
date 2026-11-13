"""School-admin issuance uses operator authorization and synthetic services."""
import json
import time

from api.auth.security import hash_token
from api.config import settings
from api.models.errors import AdminAppException
from api.routes import school_admin_routes


def create_school(client):
    result = client.post("/api/admin/schools", json={"name": "합성 학교", "region": "합성 지역"})
    assert result.status_code == 201
    return result.json()["school"]


def test_assignment_lists_and_deactivates_with_audit(authed_client, mock_db, monkeypatch):
    school = create_school(authed_client)
    calls = []

    def fake_service(payload):
        calls.append(payload)
        if payload["action"] == "list":
            return {"school_id": payload["school_id"], "admins": [], "has_more": False}
        if payload["action"] == "deactivate":
            return {"school_id": payload["school_id"], "admin_id": payload["admin_id"], "state": "disabled"}
        return {"school_id": payload["school_id"], "admin_id": "test-admin", "state": "active",
                "setup_url": "https://example.invalid/secret-setup-link", "setup_link_status": "ready"}

    monkeypatch.setattr(school_admin_routes, "school_admin_request", fake_service)
    base = f"/api/admin/schools/{school['school_id']}/school-admins"
    assert authed_client.get(base).status_code == 200
    assigned = authed_client.post(base, json={"name": "합성 관리자", "email": "admin@example.invalid"})
    assert assigned.status_code == 200
    assert assigned.json()["setup_url"].endswith("secret-setup-link")
    assert calls[-1]["school_name"] == "합성 학교"
    assert calls[-1]["send_setup_email"] is True
    assert "no-store" in assigned.headers["cache-control"]
    disabled = authed_client.post(base + "/test-admin/deactivate", json={})
    assert disabled.status_code == 200
    logs = list(mock_db.collection("adminAuditLogs").stream())
    audit = json.dumps([doc.to_dict() for doc in logs], ensure_ascii=False)
    assert "school_admin.assign" in audit and "school_admin.deactivate" in audit
    assert "secret-setup-link" not in audit and "admin@example.invalid" not in audit


def test_assignment_requires_write_permission_csrf_and_recent_auth(make_admin_client, authed_client, mock_db, monkeypatch):
    school = create_school(authed_client)
    called = []
    monkeypatch.setattr(school_admin_routes, "school_admin_request", lambda data: called.append(data))
    path = f"/api/admin/schools/{school['school_id']}/school-admins"
    body = {"name": "합성 관리자", "email": "admin@example.invalid"}
    reader = make_admin_client("reader", permissions=["schools.read"])
    assert reader.get(path).status_code == 403
    assert reader.post(path, json=body).status_code == 403
    authed_client.headers.pop("x-csrf-token")
    assert authed_client.post(path, json=body).status_code == 403
    authed_client.headers["x-csrf-token"] = authed_client.csrf_token
    cookie = next(item.value for item in authed_client.cookies.jar if item.name == settings.cookie_name)
    mock_db.collection("adminSessions").document(hash_token(cookie)).update({"auth_time": int(time.time()) - 7200})
    assert authed_client.post(path, json=body).status_code == 401
    assert called == []


def test_archived_school_cannot_receive_new_admin(authed_client, monkeypatch):
    school = create_school(authed_client)
    school_id = school["school_id"]
    updated = authed_client.patch(f"/api/admin/schools/{school_id}",
                                  json={"status": "archived", "expected_revision": school["revision"]})
    assert updated.status_code == 200
    called = []
    monkeypatch.setattr(school_admin_routes, "school_admin_request", lambda data: called.append(data))
    result = authed_client.post(f"/api/admin/schools/{school_id}/school-admins",
                                json={"name": "합성 관리자", "email": "admin@example.invalid"})
    assert result.status_code == 409
    assert called == []


def test_failed_bridge_is_audited_without_secrets(authed_client, mock_db, monkeypatch):
    school = create_school(authed_client)
    def fail(_):
        raise AdminAppException("SCHOOL_ADMIN_SERVICE_UNAVAILABLE", "연결 실패", 503)
    monkeypatch.setattr(school_admin_routes, "school_admin_request", fail)
    result = authed_client.post(f"/api/admin/schools/{school['school_id']}/school-admins",
                                json={"name": "합성 관리자", "email": "admin@example.invalid"})
    assert result.status_code == 503
    logs = [x.to_dict() for x in mock_db.collection("adminAuditLogs").stream()]
    assert any(x["action"] == "school_admin.assign" and x["result"] == "failed" for x in logs)
    assert "admin@example.invalid" not in json.dumps(logs)


def test_internal_status_returns_only_registry_state(authed_client, monkeypatch):
    # The test-only service bypass requires app_env=test, a demo- project and a loopback emulator.
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "firestore_emulator_host", "127.0.0.1:8080")
    school = create_school(authed_client)
    result = authed_client.get(f"/api/internal/schools/{school['school_id']}/admin-status")
    assert result.status_code == 200
    assert result.json() == {"school_id": school["school_id"], "status": "active"}


def test_internal_status_rejects_unauthenticated_service(authed_client, monkeypatch):
    school = create_school(authed_client)
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "teacher_app_service_account_email", "teacher@example.iam.gserviceaccount.com")
    monkeypatch.setattr(settings, "admin_service_audience", "https://admin.example.invalid")
    result = authed_client.get(f"/api/internal/schools/{school['school_id']}/admin-status")
    assert result.status_code == 401
