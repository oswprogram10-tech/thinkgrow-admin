import hashlib
import pytest
from datetime import datetime, timedelta, timezone
from api.config import settings
from api.repositories.firestore import get_firestore_db


@pytest.fixture(autouse=True)
def teacher_service_bypass(monkeypatch):
    # School-admin decisions arrive through the teacher service. The test-only
    # service bypass needs app_env=test, a demo- project and a loopback emulator.
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "firestore_emulator_host", "127.0.0.1:8080")

def _seed_join_request(
    db,
    request_id: str,
    school_id: str,
    invite_id: str,
    email: str,
    name: str,
    status: str = "pending",
    generation: int = 1,
    expires_delta_seconds: int = 604800, # 7 days
):
    now = datetime.now(timezone.utc)
    email_hash = hashlib.sha256(email.lower().strip().encode("utf-8")).hexdigest()
    expires_at = (now + timedelta(seconds=expires_delta_seconds)).isoformat()
    doc = {
        "schema_version": 1,
        "request_id": request_id,
        "school_id": school_id,
        "invite_id": invite_id,
        "invite_generation": generation,
        "name": name,
        "email": email,
        "email_hash": email_hash,
        "applicant_key_hash": hashlib.sha256(b"secret_key").hexdigest(),
        "status": status,
        "request_expires_at": expires_at,
        "approval_expires_at": None,
        "approval_revision": None,
        "decided_by_admin_uid": None,
        "decided_at": None,
        "public_reason": None,
        "internal_note": None,
        "capacity_reserved": False,
        "completed_teacher_id": None,
        "revision": 1,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    db.collection("teacherJoinRequests").document(request_id).set(doc)
    db.collection("teacherJoinRequestEmailIndex").document(email_hash).set({
        "schema_version": 1,
        "email_hash": email_hash,
        "active_request_id": request_id,
        "school_id": school_id,
        "status": status,
        "updated_at": now.isoformat(),
    })
    return doc


def school_admin_post(client, school_id, path, body):
    """Decide a sign-up as the school administrator (through the teacher service)."""
    return client.post(f"/api/internal/school-admin/join-requests/{path}",
                       json={**body, "school_id": school_id, "school_admin_id": "sa_test"})

def test_list_join_requests(authed_client):
    db = get_firestore_db()
    # 1. Setup school & invite
    res_school = authed_client.post("/api/admin/schools", json={"name": "대구 달성 초등학교", "region": "대구광역시"})
    school_id = res_school.json()["school"]["school_id"]

    res_inv = authed_client.post(f"/api/admin/schools/{school_id}/invites", json={"max_uses": 20})
    invite_id = res_inv.json()["invite"]["invite_id"]

    # 2. Seed 2 pending, 1 rejected
    _seed_join_request(db, "req_1", school_id, invite_id, "teacher1@school.kr", "김선생", status="pending")
    _seed_join_request(db, "req_2", school_id, invite_id, "teacher2@school.kr", "이선생", status="pending")
    _seed_join_request(db, "req_3", school_id, invite_id, "teacher3@school.kr", "박선생", status="rejected")

    # 3. Query all
    res_all = authed_client.get(f"/api/admin/join-requests?school_id={school_id}")
    assert res_all.status_code == 200
    data = res_all.json()
    assert data["total_count"] == 3
    assert data["pending_count"] == 2

    # 4. Filter by status=pending
    res_pending = authed_client.get(f"/api/admin/join-requests?school_id={school_id}&status=pending")
    assert res_pending.status_code == 200
    assert res_pending.json()["total_count"] == 2
    assert all(r["status"] == "pending" for r in res_pending.json()["requests"])

def test_approve_request_expiration_boundary(authed_client):
    """
    P1 Verification:
    Tests request_expires_at boundary in approval transaction.
    Expired requests must fail approval (409) and transition to expired without holding capacity.
    """
    db = get_firestore_db()
    res_school = authed_client.post("/api/admin/schools", json={"name": "만료검증학교", "region": "서울"})
    school_id = res_school.json()["school"]["school_id"]

    res_inv = authed_client.post(f"/api/admin/schools/{school_id}/invites", json={"max_uses": 10})
    invite_id = res_inv.json()["invite"]["invite_id"]

    # Seed an already expired request (-10 seconds)
    _seed_join_request(
        db,
        "req_expired",
        school_id,
        invite_id,
        "expired@school.kr",
        "만료교사",
        status="pending",
        expires_delta_seconds=-10,
    )

    # Attempt to approve expired request -> MUST fail with 409
    res_app_expired = school_admin_post(authed_client, school_id, "req_expired/approve", {
        "expected_revision": 1,
        "approval_days": 7,
    })
    assert res_app_expired.status_code == 409
    assert "expired" in res_app_expired.json()["message"].lower()

    # Invariant check: invite reserved_uses MUST remain 0
    inv_doc = db.collection("schoolInvites").document(invite_id).get().to_dict()
    assert inv_doc["reserved_uses"] == 0

    # Join request status in DB should be expired
    req_doc = db.collection("teacherJoinRequests").document("req_expired").get().to_dict()
    assert req_doc["status"] == "expired"
    assert req_doc["capacity_reserved"] is False
    email_hash = hashlib.sha256("expired@school.kr".encode("utf-8")).hexdigest()
    assert not db.collection("teacherJoinRequestEmailIndex").document(email_hash).get().exists

    # Seed a non-expired request (+100 seconds) -> succeeds
    _seed_join_request(
        db,
        "req_valid",
        school_id,
        invite_id,
        "valid@school.kr",
        "유효교사",
        status="pending",
        expires_delta_seconds=100,
    )
    res_app_valid = school_admin_post(authed_client, school_id, "req_valid/approve", {
        "expected_revision": 1,
        "approval_days": 7,
    })
    assert res_app_valid.status_code == 200
    assert res_app_valid.json()["status"] == "approved"

    # Invariant check: reserved_uses is now 1
    inv_doc2 = db.collection("schoolInvites").document(invite_id).get().to_dict()
    assert inv_doc2["reserved_uses"] == 1


@pytest.mark.parametrize("expiry_value", [None, "not-a-date", "2026-10-22T05:00:00"])
def test_invalid_or_missing_request_expiration_fails_closed(authed_client, expiry_value):
    db = get_firestore_db()
    school_response = authed_client.post("/api/admin/schools", json={
        "name": f"만료값검증학교{str(expiry_value)[:2]}",
        "region": "서울",
    })
    school_id = school_response.json()["school"]["school_id"]
    invite_response = authed_client.post(
        f"/api/admin/schools/{school_id}/invites",
        json={"max_uses": 5},
    )
    invite_id = invite_response.json()["invite"]["invite_id"]

    request_id = f"req_invalid_expiry_{len(str(expiry_value))}"
    email = f"invalid-{len(str(expiry_value))}@school.kr"
    _seed_join_request(db, request_id, school_id, invite_id, email, "만료값교사")
    request_ref = db.collection("teacherJoinRequests").document(request_id)
    request_doc = request_ref.get().to_dict()
    if expiry_value is None:
        request_doc.pop("request_expires_at")
    else:
        request_doc["request_expires_at"] = expiry_value
    request_ref.set(request_doc)

    response = school_admin_post(authed_client, school_id, f"{request_id}/approve",
                                 {"expected_revision": 1})
    assert response.status_code == 409
    assert db.collection("teacherJoinRequests").document(request_id).get().to_dict()["status"] == "expired"
    assert db.collection("schoolInvites").document(invite_id).get().to_dict()["reserved_uses"] == 0

def test_approve_mismatch_and_revoked_invite_blocked(authed_client):
    """
    P1 Verification:
    Tests that generation mismatch, school mismatch, and revoked invites are strictly blocked in approval transaction.
    """
    db = get_firestore_db()
    # Create School A and School B
    res_a = authed_client.post("/api/admin/schools", json={"name": "학교A", "region": "서울"})
    school_a_id = res_a.json()["school"]["school_id"]

    res_b = authed_client.post("/api/admin/schools", json={"name": "학교B", "region": "부산"})
    school_b_id = res_b.json()["school"]["school_id"]

    # Issue invite for School A
    res_inv_a = authed_client.post(f"/api/admin/schools/{school_a_id}/invites", json={"max_uses": 10})
    invite_a = res_inv_a.json()["invite"]
    inv_a_id = invite_a["invite_id"]

    # 1. School Mismatch: Request claims School B, but invite is for School A
    _seed_join_request(db, "req_mismatch_school", school_b_id, inv_a_id, "sch_mismatch@school.kr", "불일치교사")
    res_app_mismatch_sch = school_admin_post(authed_client, school_b_id, "req_mismatch_school/approve", {"expected_revision": 1})
    assert res_app_mismatch_sch.status_code == 409
    assert "school" in res_app_mismatch_sch.json()["message"].lower()

    # 2. Generation Mismatch: Rotate invite code for School A to generation 2
    res_rot = authed_client.post(f"/api/admin/invites/{inv_a_id}/rotate", json={"expected_revision": invite_a["revision"], "max_uses": 10})
    new_inv_a_id = res_rot.json()["invite"]["invite_id"]

    # Request has invite_generation=1, but new invite code is generation 2
    _seed_join_request(db, "req_gen_mismatch", school_a_id, new_inv_a_id, "gen_mismatch@school.kr", "구세대교사", generation=1)
    res_app_gen_mismatch = school_admin_post(authed_client, school_a_id, "req_gen_mismatch/approve", {"expected_revision": 1})
    assert res_app_gen_mismatch.status_code == 409
    assert "generation" in res_app_gen_mismatch.json()["message"].lower()

    # 3. Revoked Invite: Request points to old revoked invite (inv_a_id)
    _seed_join_request(db, "req_revoked_inv", school_a_id, inv_a_id, "revoked_inv@school.kr", "폐기코드교사", generation=1)
    res_app_revoked = school_admin_post(authed_client, school_a_id, "req_revoked_inv/approve", {"expected_revision": 1})
    assert res_app_revoked.status_code == 409
    assert "active" in res_app_revoked.json()["message"].lower()

def test_approve_and_capacity_exhaustion(authed_client):
    db = get_firestore_db()
    # 1. School & invite with EXACTLY 1 SEAT capacity
    res_school = authed_client.post("/api/admin/schools", json={"name": "울산 남구 고등학교", "region": "울산광역시"})
    school_id = res_school.json()["school"]["school_id"]

    res_inv = authed_client.post(f"/api/admin/schools/{school_id}/invites", json={"max_uses": 1})
    invite_id = res_inv.json()["invite"]["invite_id"]

    # 2. Seed 2 applicants competing for the 1 seat (AT06)
    _seed_join_request(db, "req_compete_1", school_id, invite_id, "compete1@school.kr", "지원자1", status="pending")
    _seed_join_request(db, "req_compete_2", school_id, invite_id, "compete2@school.kr", "지원자2", status="pending")

    # 3. First applicant approval succeeds
    res_app_1 = school_admin_post(authed_client, school_id, "req_compete_1/approve", {
        "expected_revision": 1,
        "approval_days": 7,
    })
    assert res_app_1.status_code == 200
    app_1_data = res_app_1.json()
    assert app_1_data["status"] == "approved"
    assert app_1_data["capacity_reserved"] is True
    assert app_1_data["decided_by_admin_uid"] == "school_admin:sa_test"
    assert app_1_data["approval_expires_at"] is not None

    # Verify invite reserved_uses incremented to 1
    inv_doc = db.collection("schoolInvites").document(invite_id).get().to_dict()
    assert inv_doc["reserved_uses"] == 1

    # 4. Second applicant approval MUST FAIL with 409 (AT06 capacity exhaustion)
    res_app_2 = school_admin_post(authed_client, school_id, "req_compete_2/approve", {
        "expected_revision": 1,
        "approval_days": 7,
    })
    assert res_app_2.status_code == 409
    assert "capacity" in res_app_2.json()["message"].lower()

    # 5. Revoke approval of first applicant -> seat is released!
    res_revoke = school_admin_post(authed_client, school_id, "req_compete_1/revoke-approval", {
        "expected_revision": app_1_data["revision"],
    })
    assert res_revoke.status_code == 200
    assert res_revoke.json()["status"] == "revoked"
    assert res_revoke.json()["capacity_reserved"] is False

    # Check invite reserved_uses decremented back to 0
    inv_doc_after = db.collection("schoolInvites").document(invite_id).get().to_dict()
    assert inv_doc_after["reserved_uses"] == 0

    # 6. Now second applicant can be approved!
    res_app_2_retry = school_admin_post(authed_client, school_id, "req_compete_2/approve", {
        "expected_revision": 1,
        "approval_days": 7,
    })
    assert res_app_2_retry.status_code == 200
    assert res_app_2_retry.json()["status"] == "approved"

def test_reject_join_request_confidentiality(authed_client):
    db = get_firestore_db()
    res_school = authed_client.post("/api/admin/schools", json={"name": "제주 탐라 초등학교", "region": "제주특별자치도"})
    school_id = res_school.json()["school"]["school_id"]

    res_inv = authed_client.post(f"/api/admin/schools/{school_id}/invites", json={"max_uses": 10})
    invite_id = res_inv.json()["invite"]["invite_id"]

    _seed_join_request(db, "req_reject_1", school_id, invite_id, "reject@school.kr", "반려대상자", status="pending")

    # Reject with public reason and confidential internal note
    res_rej = school_admin_post(authed_client, school_id, "req_reject_1/reject", {
        "expected_revision": 1,
        "public_reason": "학교 재직 확인 서류 불일치",
    })
    assert res_rej.status_code == 200
    rej_data = res_rej.json()
    assert rej_data["status"] == "rejected"
    assert rej_data["public_reason"] == "학교 재직 확인 서류 불일치"
    assert "internal_note" not in rej_data

    # Verify audit log: internal_note is stripped from audit
    res_audit = authed_client.get("/api/admin/audit-events?target_id=req_reject_1")
    assert res_audit.status_code == 200
    events = res_audit.json()["events"]
    assert len(events) == 1
    after_summary = events[0]["after_summary"]
    assert "internal_note" not in after_summary
    assert after_summary["public_reason"] == "학교 재직 확인 서류 불일치"

def test_cannot_revoke_approval_in_completing_status(authed_client):
    db = get_firestore_db()
    res_school = authed_client.post("/api/admin/schools", json={"name": "강원 춘천 초등학교", "region": "강원도 춘천시"})
    school_id = res_school.json()["school"]["school_id"]

    res_inv = authed_client.post(f"/api/admin/schools/{school_id}/invites", json={"max_uses": 10})
    invite_id = res_inv.json()["invite"]["invite_id"]

    # Seed completing request
    doc = _seed_join_request(db, "req_comp", school_id, invite_id, "comp@school.kr", "가입진행중", status="completing")

    # Trying to revoke approval while completing -> 409 Conflict
    res_rev = school_admin_post(authed_client, school_id, "req_comp/revoke-approval", {
        "expected_revision": 1,
    })
    assert res_rev.status_code == 409
    assert "completing" in res_rev.json()["message"].lower()

def test_join_request_permissions(make_admin_client, authed_client):
    db = get_firestore_db()
    res_school = authed_client.post("/api/admin/schools", json={"name": "전주 한옥 초등학교", "region": "전북 전주시"})
    school_id = res_school.json()["school"]["school_id"]

    res_inv = authed_client.post(f"/api/admin/schools/{school_id}/invites", json={"max_uses": 10})
    invite_id = res_inv.json()["invite"]["invite_id"]

    _seed_join_request(db, "req_perm_1", school_id, invite_id, "perm@school.kr", "권한테스트", status="pending")

    # Read-only admin can still read requests.
    reader = make_admin_client("admin_reader", permissions=["join_requests.read"])

    res_get = reader.get("/api/admin/join-requests/req_perm_1")
    assert res_get.status_code == 200

    # Platform operators no longer decide teacher sign-ups, whatever their permissions.
    for client in (reader, authed_client):
        for action in ("approve", "reject", "revoke-approval"):
            res = client.post(f"/api/admin/join-requests/req_perm_1/{action}", json={"expected_revision": 1})
            assert res.status_code in (404, 405)
    assert db.collection("teacherJoinRequests").document("req_perm_1").get().to_dict()["status"] == "pending"
