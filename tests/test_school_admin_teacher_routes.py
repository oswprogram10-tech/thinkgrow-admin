"""School administrators decide teacher sign-ups and suspend teachers (synthetic data)."""
import pytest

from api.config import settings
from api.repositories.firestore import get_firestore_db
from tests.test_join_requests_api import _seed_join_request

BASE = "/api/internal/school-admin"


@pytest.fixture(autouse=True)
def teacher_service_bypass(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "firestore_emulator_host", "127.0.0.1:8080")


def school_with_invite(client, name):
    school_id = client.post("/api/admin/schools", json={"name": name, "region": "합성"}).json()["school"]["school_id"]
    invite_id = client.post(f"/api/admin/schools/{school_id}/invites", json={"max_uses": 5}).json()["invite"]["invite_id"]
    return school_id, invite_id


def actor(school_id, **extra):
    return {"school_id": school_id, "school_admin_id": "sa_1", **extra}


def test_list_is_school_scoped_and_hides_internal_note(authed_client):
    db = get_firestore_db()
    school_a, invite_a = school_with_invite(authed_client, "합성A초")
    school_b, invite_b = school_with_invite(authed_client, "합성B초")
    _seed_join_request(db, "req_a", school_a, invite_a, "a@school.kr", "에이교사")
    _seed_join_request(db, "req_b", school_b, invite_b, "b@school.kr", "비교사")
    doc = db.collection("teacherJoinRequests").document("req_a").get().to_dict()
    doc["internal_note"] = "운영 메모"
    db.collection("teacherJoinRequests").document("req_a").set(doc)

    listed = authed_client.post(f"{BASE}/join-requests/list", json=actor(school_a))
    assert listed.status_code == 200
    body = listed.json()
    assert body["status"] == "pending" and body["pending_count"] == 1
    assert [row["request_id"] for row in body["requests"]] == ["req_a"]
    assert "internal_note" not in body["requests"][0]

    # A request of another school is not found, whatever the action.
    for action in ("approve", "reject", "revoke-approval"):
        result = authed_client.post(f"{BASE}/join-requests/req_b/{action}",
                                    json=actor(school_a, expected_revision=1))
        assert result.status_code == 404
    assert db.collection("teacherJoinRequests").document("req_b").get().to_dict()["status"] == "pending"


def test_approve_records_the_school_admin_and_audits(authed_client):
    db = get_firestore_db()
    school_id, invite_id = school_with_invite(authed_client, "합성C초")
    _seed_join_request(db, "req_c", school_id, invite_id, "c@school.kr", "씨교사")
    approved = authed_client.post(f"{BASE}/join-requests/req_c/approve",
                                  json=actor(school_id, expected_revision=1))
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    assert approved.json()["decided_by_admin_uid"] == "school_admin:sa_1"
    events = [e.to_dict() for e in db.collection("adminAuditLogs").stream()]
    assert any(e["action"] == "join_requests.approve" and e["admin_uid"] == "school_admin:sa_1" for e in events)


def test_closed_or_unknown_school_cannot_decide(authed_client):
    db = get_firestore_db()
    school_id, invite_id = school_with_invite(authed_client, "합성D초")
    _seed_join_request(db, "req_d", school_id, invite_id, "d@school.kr", "디교사")
    school = db.collection("schools").document(school_id).get().to_dict()
    school["status"] = "archived"
    db.collection("schools").document(school_id).set(school)
    assert authed_client.post(f"{BASE}/join-requests/list", json=actor(school_id)).status_code == 409
    assert authed_client.post(f"{BASE}/join-requests/list", json=actor("missing")).status_code == 404
    assert authed_client.post(f"{BASE}/join-requests/list", json=actor("../x")).status_code == 404


def test_suspend_teacher_only_in_own_school(authed_client):
    db = get_firestore_db()
    school_a, _ = school_with_invite(authed_client, "합성E초")
    school_b, _ = school_with_invite(authed_client, "합성F초")
    db.collection("schoolMemberships").document("teacher_e").set(
        {"schema_version": 1, "teacher_id": "teacher_e", "uid": "uid_e", "school_id": school_a,
         "state": "active", "revision": 1})

    other = authed_client.post(f"{BASE}/teachers/teacher_e/suspend", json=actor(school_b))
    assert other.status_code == 404
    assert db.collection("schoolMemberships").document("teacher_e").get().to_dict()["state"] == "active"

    done = authed_client.post(f"{BASE}/teachers/teacher_e/suspend", json=actor(school_a))
    assert done.status_code == 200 and done.json()["state"] == "suspended"
    stored = db.collection("schoolMemberships").document("teacher_e").get().to_dict()
    assert stored["state"] == "suspended" and stored["suspended_by"] == "school_admin:sa_1"
    assert stored["revision"] == 2
    again = authed_client.post(f"{BASE}/teachers/teacher_e/suspend", json=actor(school_a))
    assert again.status_code == 200
    assert db.collection("schoolMemberships").document("teacher_e").get().to_dict()["revision"] == 2
    events = [e.to_dict() for e in db.collection("adminAuditLogs").stream()]
    assert [e["action"] for e in events if e["target_id"] == "teacher_e"] == ["memberships.suspend"]


def test_routes_require_the_teacher_service(authed_client, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "teacher_app_service_account_email", "teacher@example.iam.gserviceaccount.com")
    monkeypatch.setattr(settings, "admin_service_audience", "https://admin.example.invalid")
    result = authed_client.post(f"{BASE}/join-requests/list", json=actor("any"))
    assert result.status_code == 401


def test_reactivate_restores_only_a_suspended_membership_in_own_school(authed_client):
    db = get_firestore_db()
    school_a, _ = school_with_invite(authed_client, "합성G초")
    school_b, _ = school_with_invite(authed_client, "합성H초")
    db.collection("schoolMemberships").document("teacher_g").set(
        {"schema_version": 1, "teacher_id": "teacher_g", "uid": "uid_g", "school_id": school_a,
         "state": "active", "revision": 1})
    db.collection("schoolMemberships").document("teacher_legacy").set(
        {"schema_version": 1, "teacher_id": "teacher_legacy", "school_id": school_a,
         "state": "legacy_unassigned", "revision": 1})
    assert authed_client.post(f"{BASE}/teachers/teacher_g/suspend", json=actor(school_a)).status_code == 200

    assert authed_client.post(f"{BASE}/teachers/teacher_g/reactivate", json=actor(school_b)).status_code == 404
    assert authed_client.post(f"{BASE}/teachers/teacher_legacy/reactivate",
                              json=actor(school_a)).status_code == 409
    done = authed_client.post(f"{BASE}/teachers/teacher_g/reactivate", json=actor(school_a))
    assert done.status_code == 200 and done.json()["state"] == "active"
    stored = db.collection("schoolMemberships").document("teacher_g").get().to_dict()
    assert stored["state"] == "active" and stored["reactivated_by"] == "school_admin:sa_1"
    assert stored["revision"] == 3
    again = authed_client.post(f"{BASE}/teachers/teacher_g/reactivate", json=actor(school_a))
    assert again.status_code == 200
    assert db.collection("schoolMemberships").document("teacher_g").get().to_dict()["revision"] == 3
    events = [e.to_dict()["action"] for e in db.collection("adminAuditLogs").stream()
              if e.to_dict()["target_id"] == "teacher_g"]
    assert sorted(events) == ["memberships.reactivate", "memberships.suspend"]
