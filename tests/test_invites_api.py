import hashlib
import pytest
from tests.mock_firestore import MockFirestoreClient
from api.repositories.firestore import get_firestore_db

def test_issue_invite_and_leak_free_storage(authed_client):
    # 1. Create a school (status defaults to active)
    res_school = authed_client.post("/api/admin/schools", json={
        "name": "인천 미래 초등학교",
        "region": "인천광역시 연수구",
    })
    assert res_school.status_code == 201
    school_id = res_school.json()["school"]["school_id"]

    # 2. Issue invite (expect 201 Created)
    res_issue = authed_client.post(f"/api/admin/schools/{school_id}/invites", json={
        "max_uses": 50,
        "expires_days": 14,
        "memo": "2026학년도 1학기 교사용",
    })
    assert res_issue.status_code == 201
    assert "no-store" in res_issue.headers.get("Cache-Control", "")

    issue_data = res_issue.json()
    raw_code = issue_data["code"]
    invite = issue_data["invite"]

    # Format check: SGI1.<invite_id>.<secret>
    assert raw_code.startswith("SGI1.")
    assert invite["invite_id"] in raw_code
    assert invite["school_id"] == school_id
    assert invite["max_uses"] == 50
    assert invite["successful_uses"] == 0
    assert invite["reserved_uses"] == 0
    assert invite["generation"] == 1
    assert invite["status"] == "active"

    # 3. AT05 Leak-Free Storage Check:
    # Check underlying Firestore storage: raw_code must NEVER exist in DB, only token_hash!
    db = get_firestore_db()
    raw_stored_doc = db.collection("schoolInvites").document(invite["invite_id"]).get().to_dict()
    assert "code" not in raw_stored_doc
    assert raw_stored_doc["token_hash"] == hashlib.sha256(raw_code.encode("utf-8")).hexdigest()

    # 4. List invites for school: token_hash and raw code MUST be omitted
    res_list = authed_client.get(f"/api/admin/schools/{school_id}/invites")
    assert res_list.status_code == 200
    invites_list = res_list.json()["invites"]
    assert len(invites_list) == 1
    listed = invites_list[0]
    assert "code" not in listed
    assert "token_hash" not in listed
    assert listed["invite_id"] == invite["invite_id"]

def test_school_status_blocks_issue_and_rotation(authed_client):
    """
    P1 Verification:
    Tests active, enrollment_closed, and archived boundaries for BOTH issuance and rotation.
    Only active schools can issue or rotate invite codes.
    """
    # 1. Active school -> issue and rotate succeed
    res_school = authed_client.post("/api/admin/schools", json={
        "name": "상태검증초등학교",
        "region": "서울",
    })
    school = res_school.json()["school"]
    s_id = school["school_id"]

    res_inv1 = authed_client.post(f"/api/admin/schools/{s_id}/invites", json={"max_uses": 20})
    assert res_inv1.status_code == 201
    inv_1 = res_inv1.json()["invite"]

    res_rot1 = authed_client.post(f"/api/admin/invites/{inv_1['invite_id']}/rotate", json={
        "expected_revision": inv_1["revision"],
        "max_uses": 20,
    })
    assert res_rot1.status_code == 201
    inv_2 = res_rot1.json()["invite"]
    assert inv_2["generation"] == 2

    # 2. Transition school to enrollment_closed
    res_patch1 = authed_client.patch(f"/api/admin/schools/{s_id}", json={
        "status": "enrollment_closed",
        "expected_revision": school["revision"],
    })
    assert res_patch1.status_code == 200
    school_rev2 = res_patch1.json()["revision"]

    # In enrollment_closed status:
    # A) New issue must fail with 409
    res_issue_closed = authed_client.post(f"/api/admin/schools/{s_id}/invites", json={"max_uses": 20})
    assert res_issue_closed.status_code == 409
    assert "active" in res_issue_closed.json()["message"].lower()

    # B) Rotation must fail with 409
    res_rot_closed = authed_client.post(f"/api/admin/invites/{inv_2['invite_id']}/rotate", json={
        "expected_revision": inv_2["revision"],
        "max_uses": 20,
    })
    assert res_rot_closed.status_code == 409
    assert "active" in res_rot_closed.json()["message"].lower()

    # 3. Transition school to archived
    res_patch2 = authed_client.patch(f"/api/admin/schools/{s_id}", json={
        "status": "archived",
        "expected_revision": school_rev2,
    })
    assert res_patch2.status_code == 200

    # In archived status:
    # A) New issue must fail with 409
    res_issue_archived = authed_client.post(f"/api/admin/schools/{s_id}/invites", json={"max_uses": 20})
    assert res_issue_archived.status_code == 409

    # B) Rotation must fail with 409
    res_rot_archived = authed_client.post(f"/api/admin/invites/{inv_2['invite_id']}/rotate", json={
        "expected_revision": inv_2["revision"],
        "max_uses": 20,
    })
    assert res_rot_archived.status_code == 409

def test_rotate_and_revoke_invite(authed_client):
    # 1. Create school and initial invite
    res_school = authed_client.post("/api/admin/schools", json={
        "name": "대전 과학 중학교",
        "region": "대전광역시 유성구",
    })
    school_id = res_school.json()["school"]["school_id"]

    res_init = authed_client.post(f"/api/admin/schools/{school_id}/invites", json={"max_uses": 30})
    invite_1 = res_init.json()["invite"]
    inv_id_1 = invite_1["invite_id"]

    # 2. Rotate with stale revision -> 409
    res_stale = authed_client.post(f"/api/admin/invites/{inv_id_1}/rotate", json={
        "expected_revision": invite_1["revision"] + 99,
        "max_uses": 30,
    })
    assert res_stale.status_code == 409

    # 3. Valid rotate (expect 201 Created)
    res_rot = authed_client.post(f"/api/admin/invites/{inv_id_1}/rotate", json={
        "expected_revision": invite_1["revision"],
        "max_uses": 40,
        "memo": "회전된 새 코드",
    })
    assert res_rot.status_code == 201
    rot_data = res_rot.json()
    new_code = rot_data["code"]
    new_invite = rot_data["invite"]

    assert new_invite["generation"] == 2
    assert new_invite["max_uses"] == 40
    assert new_invite["status"] == "active"
    assert new_invite["invite_id"] != inv_id_1

    # Verify old invite is revoked
    db = get_firestore_db()
    old_doc = db.collection("schoolInvites").document(inv_id_1).get().to_dict()
    assert old_doc["status"] == "revoked"
    assert old_doc["revision"] == invite_1["revision"] + 1

    # 4. Revoke the new invite
    res_revoke = authed_client.post(f"/api/admin/invites/{new_invite['invite_id']}/revoke", json={
        "expected_revision": new_invite["revision"],
    })
    assert res_revoke.status_code == 200
    assert res_revoke.json()["status"] == "revoked"

def test_invite_permissions(make_admin_client, authed_client):
    res_school = authed_client.post("/api/admin/schools", json={
        "name": "광주 예술 고등학교",
        "region": "광주광역시 북구",
    })
    school_id = res_school.json()["school"]["school_id"]

    # Client without invites.issue
    limited_client = make_admin_client("admin_no_issue", permissions=["schools.read"])
    res_issue = limited_client.post(f"/api/admin/schools/{school_id}/invites", json={"max_uses": 10})
    assert res_issue.status_code == 403
    assert res_issue.json()["code"] == "ADMIN_FORBIDDEN"
