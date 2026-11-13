"""School applications: submitted by the teacher service, decided by operators (synthetic)."""
import pytest

from api.config import settings
from api.models.errors import AdminAppException
from api.repositories.firestore import get_firestore_db
from api.routes import school_application_routes

APPLY = "/api/internal/school-applications"
BASE = "/api/admin/school-applications"


@pytest.fixture(autouse=True)
def teacher_service_bypass(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "firestore_emulator_host", "127.0.0.1:8080")


@pytest.fixture
def provision(monkeypatch):
    calls = []

    def fake(payload):
        calls.append(payload)
        return {"admin_id": "sa_new", "school_id": payload["school_id"],
                "setup_url": "https://example.invalid/setup"}

    monkeypatch.setattr(school_application_routes, "school_admin_request", fake)
    return calls


def apply(client, email="head@school.kr", name="합성초등학교"):
    return client.post(APPLY, json={"school_name": name, "region": "합성시",
                                    "applicant_name": "합성 교감", "applicant_email": email})


def test_submit_list_and_duplicate_pending(authed_client):
    created = apply(authed_client)
    assert created.status_code == 200 and created.json()["status"] == "pending"
    assert apply(authed_client, email="HEAD@school.kr").status_code == 409
    assert apply(authed_client, email="bad-email").status_code == 400
    listed = authed_client.get(BASE).json()
    assert [row["school_name"] for row in listed["applications"]] == ["합성초등학교"]
    assert "email_hash" not in listed["applications"][0]


def test_approve_creates_school_and_issues_school_admin(authed_client, provision):
    application_id = apply(authed_client).json()["application_id"]
    approved = authed_client.post(f"{BASE}/{application_id}/approve", json={"expected_revision": 1})
    assert approved.status_code == 200
    body = approved.json()
    assert body["application"]["status"] == "approved"
    assert body["school_admin"]["setup_url"] == "https://example.invalid/setup"
    school_id = body["application"]["school_id"]
    school = get_firestore_db().collection("schools").document(school_id).get().to_dict()
    assert school["name"] == "합성초등학교" and school["status"] == "active"
    assert provision[-1] == {"action": "provision", "school_id": school_id, "school_name": "합성초등학교",
                             "name": "합성 교감", "email": "head@school.kr", "send_setup_email": True}
    # The applicant may apply again once the previous one is decided.
    assert apply(authed_client, name="합성중학교").status_code == 200


def test_failed_issuance_keeps_the_school_and_retry_reuses_it(authed_client, monkeypatch):
    application_id = apply(authed_client).json()["application_id"]

    def failing(payload):
        raise AdminAppException("SCHOOL_ADMIN_SERVICE_UNAVAILABLE", "연결 실패", 503)

    monkeypatch.setattr(school_application_routes, "school_admin_request", failing)
    failed = authed_client.post(f"{BASE}/{application_id}/approve", json={"expected_revision": 1})
    assert failed.status_code == 503
    pending = authed_client.get(BASE).json()["applications"][0]
    assert pending["status"] == "pending" and pending["school_id"] and pending["revision"] == 2
    assert authed_client.post(f"{BASE}/{application_id}/reject",
                              json={"expected_revision": 2}).status_code == 409

    monkeypatch.setattr(school_application_routes, "school_admin_request",
                        lambda payload: {"admin_id": "sa_retry", "setup_url": "https://example.invalid/s"})
    retried = authed_client.post(f"{BASE}/{application_id}/approve", json={"expected_revision": 2})
    assert retried.status_code == 200
    assert retried.json()["application"]["school_id"] == pending["school_id"]
    schools = [s.to_dict() for s in get_firestore_db().collection("schools").stream()]
    assert len([s for s in schools if s["name"] == "합성초등학교"]) == 1


def test_reject_and_permissions(authed_client, make_admin_client, provision):
    application_id = apply(authed_client).json()["application_id"]
    reader = make_admin_client("reader", permissions=["schools.read"])
    assert reader.get(BASE).status_code == 200
    assert reader.post(f"{BASE}/{application_id}/approve", json={"expected_revision": 1}).status_code == 403
    assert authed_client.post(f"{BASE}/{application_id}/approve", json={"expected_revision": 9}).status_code == 409
    rejected = authed_client.post(f"{BASE}/{application_id}/reject",
                                  json={"expected_revision": 1, "public_reason": " 학교 확인 불가 "})
    assert rejected.status_code == 200
    assert rejected.json()["application"]["status"] == "rejected"
    assert rejected.json()["application"]["public_reason"] == "학교 확인 불가"
    assert authed_client.post(f"{BASE}/{application_id}/approve", json={"expected_revision": 2}).status_code == 409
    assert provision == []
    events = [e.to_dict()["action"] for e in get_firestore_db().collection("adminAuditLogs").stream()]
    assert "school_applications.reject" in events


def test_submit_requires_the_teacher_service(authed_client, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "teacher_app_service_account_email", "teacher@example.iam.gserviceaccount.com")
    monkeypatch.setattr(settings, "admin_service_audience", "https://admin.example.invalid")
    assert apply(authed_client).status_code == 401
