"""Synthetic transport checks for the operator-to-classroom bridge."""
import io
import json
from urllib.error import HTTPError

import pytest
from google.oauth2 import id_token

from api.config import settings
from api.integrations import school_admin_directory as directory
from api.models.errors import AdminAppException


class Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, _limit):
        return self.payload


def test_production_bridge_uses_identity_token_and_expected_school(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "teacher_directory_url", "https://classroom.example.invalid")
    monkeypatch.setattr(settings, "teacher_directory_service_account_email", "service@example.iam.gserviceaccount.com")
    audiences = []
    monkeypatch.setattr(id_token, "fetch_id_token", lambda request, audience: audiences.append(audience) or "synthetic-token")
    requests = []
    def open_request(request, timeout):
        requests.append(request)
        return Response({"school_id": "school-a", "admins": [], "has_more": False})
    monkeypatch.setattr(directory, "urlopen", open_request)
    assert directory.school_admin_request({"action": "list", "school_id": "school-a"})["school_id"] == "school-a"
    assert audiences == ["https://classroom.example.invalid"]
    assert requests[0].get_header("Authorization") == "Bearer synthetic-token"
    assert requests[0].full_url.endswith("/api/internal/admin/school-admins")


def test_wrong_school_or_unsafe_setup_link_fails_closed(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "teacher_directory_url", "http://127.0.0.1:9999")
    for result in ({"school_id": "other"}, {"school_id": "school-a", "setup_url": "http://bad.invalid"}):
        monkeypatch.setattr(directory, "urlopen", lambda request, timeout, item=result: Response(item))
        with pytest.raises(AdminAppException) as raised:
            directory.school_admin_request({"action": "provision", "school_id": "school-a"})
        assert raised.value.code == "SCHOOL_ADMIN_SERVICE_UNAVAILABLE"


def test_setup_email_status_is_passed_on_and_defaults_to_not_requested(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "teacher_directory_url", "http://127.0.0.1:9999")
    issued = {"school_id": "school-a", "admin_id": "sa_1", "state": "active",
              "setup_url": "https://example.invalid/setup", "setup_link_status": "ready"}
    for reported, expected in (("sent", "sent"), ("failed", "failed"), (None, "not_requested"),
                               ("<script>", "not_requested")):
        body = dict(issued, setup_email_status=reported) if reported else dict(issued)
        monkeypatch.setattr(directory, "urlopen", lambda request, timeout, item=body: Response(item))
        result = directory.school_admin_request({"action": "provision", "school_id": "school-a",
                                                 "send_setup_email": True})
        assert result["setup_email_status"] == expected


def test_known_conflict_does_not_echo_upstream_content(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "teacher_directory_url", "http://localhost:9999")
    body = json.dumps({"code": "ACCOUNT_ROLE_CONFLICT", "error": "secret-upstream-content"}).encode()
    def fail(request, timeout):
        raise HTTPError(request.full_url, 409, "conflict", {}, io.BytesIO(body))
    monkeypatch.setattr(directory, "urlopen", fail)
    with pytest.raises(AdminAppException) as raised:
        directory.school_admin_request({"action": "provision", "school_id": "school-a"})
    assert raised.value.code == "ACCOUNT_ROLE_CONFLICT"
    assert "secret-upstream-content" not in str(raised.value)
