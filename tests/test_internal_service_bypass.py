"""The internal teacher-service authentication bypass must be explicitly isolated."""
import pytest
from fastapi import HTTPException
from starlette.requests import Request

from api.auth.internal_service import require_teacher_application_service
from api.config import settings


def _request() -> Request:
    return Request({
        "type": "http",
        "method": "GET",
        "path": "/api/internal/teacher-applications/ping",
        "headers": [],
        "query_string": b"",
    })


def _configure(monkeypatch, *, project: str, emulator: str) -> None:
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "firebase_project_id", project)
    monkeypatch.setattr(settings, "firestore_emulator_host", emulator)
    monkeypatch.setattr(settings, "teacher_app_service_account_email",
                        "teacher-service@example.iam.gserviceaccount.com")
    monkeypatch.setattr(settings, "admin_service_audience", "https://admin.example.test")


def _assert_authentication_required(monkeypatch, *, project: str, emulator: str) -> None:
    _configure(monkeypatch, project=project, emulator=emulator)
    with pytest.raises(HTTPException) as error:
        require_teacher_application_service(_request())
    assert error.value.status_code in (401, 503)


def test_bypass_requires_demo_project(monkeypatch):
    _assert_authentication_required(
        monkeypatch,
        project="thinkgrow-admin-production",
        emulator="127.0.0.1:8080",
    )


def test_bypass_requires_loopback_emulator(monkeypatch):
    _assert_authentication_required(
        monkeypatch,
        project="demo-thinkgrow-admin",
        emulator="",
    )


def test_bypass_allowed_for_isolated_test(monkeypatch):
    _configure(
        monkeypatch,
        project="demo-thinkgrow-admin",
        emulator="127.0.0.1:8080",
    )
    assert require_teacher_application_service(_request()) is None
