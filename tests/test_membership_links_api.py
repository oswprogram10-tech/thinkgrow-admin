import time
import pytest
from api.repositories.memberships import generate_preview_token

def setup_test_entities(mock_db, authed_client):
    # Create an active school
    res_school = authed_client.post("/api/admin/schools", json={
        "name": "성동중학교",
        "region": "서울특별시 성동구",
    })
    assert res_school.status_code == 201
    school_id = res_school.json()["school"]["school_id"]

    # Seed an existing legacy teacher in teachers collection
    teacher_id = "teacher_legacy_001"
    teacher_data = {
        "uid": "fb_uid_legacy_teacher_001",
        "name": "박선생",
        "email": "teacher.park@dongma.ms.kr",
        "active": True,
        "school_id": None,
        "school_name": "기존에직접입력한학교명",
        "created_at": "2026-09-01T00:00:00Z",
    }
    mock_db.collection("teachers").document(teacher_id).set(teacher_data)

    return school_id, teacher_id, teacher_data

def test_preview_membership_link_normal(authed_client, mock_db):
    school_id, teacher_id, _ = setup_test_entities(mock_db, authed_client)

    res = authed_client.post("/api/admin/membership-links/preview", json={
        "teacher_id": teacher_id,
        "school_id": school_id,
    })
    assert res.status_code == 200
    data = res.json()
    assert data["teacher_id"] == teacher_id
    assert data["teacher_name"] == "박선생"
    assert data["masked_email"] == "te***@dongma.ms.kr"
    assert data["school_id"] == school_id
    assert data["school_name"] == "성동중학교"
    assert data["current_state"] == "legacy_unassigned"
    assert data["target_state"] == "active"
    assert data["expected_revision"] == 0
    assert "preview_token" in data
    assert "preview_hash" in data
    assert "expires_at" in data

def test_preview_membership_link_teacher_not_found(authed_client, mock_db):
    school_id, _, _ = setup_test_entities(mock_db, authed_client)

    res = authed_client.post("/api/admin/membership-links/preview", json={
        "teacher_id": "nonexistent_teacher",
        "school_id": school_id,
    })
    assert res.status_code == 404
    assert res.json()["code"] == "TEACHER_NOT_FOUND"

def test_preview_membership_link_school_not_active(authed_client, mock_db):
    school_id, teacher_id, _ = setup_test_entities(mock_db, authed_client)

    # Archive school
    mock_db.collection("schools").document(school_id).update({"status": "archived"})

    res = authed_client.post("/api/admin/membership-links/preview", json={
        "teacher_id": teacher_id,
        "school_id": school_id,
    })
    assert res.status_code == 409
    assert res.json()["code"] == "SCHOOL_NOT_ACTIVE"

def test_commit_membership_link_normal(authed_client, mock_db):
    school_id, teacher_id, original_teacher_data = setup_test_entities(mock_db, authed_client)

    # 1. Preview
    res_preview = authed_client.post("/api/admin/membership-links/preview", json={
        "teacher_id": teacher_id,
        "school_id": school_id,
    })
    assert res_preview.status_code == 200
    preview = res_preview.json()

    # 2. Commit
    res_commit = authed_client.post("/api/admin/membership-links/commit", json={
        "request_id": "req_commit_001",
        "teacher_id": teacher_id,
        "school_id": school_id,
        "preview_token": preview["preview_token"],
        "expected_revision": preview["expected_revision"],
    })
    assert res_commit.status_code == 200
    commit_data = res_commit.json()
    assert commit_data["success"] is True
    membership = commit_data["membership"]
    assert membership["teacher_id"] == teacher_id
    assert membership["school_id"] == school_id
    assert membership["state"] == "active"
    assert membership["display_name"] == "박선생"
    assert membership["masked_email"] == "te***@dongma.ms.kr"
    assert membership["revision"] == 1

    # 3. Verify Firestore document
    doc = mock_db.collection("schoolMemberships").document(teacher_id).get().to_dict()
    assert doc is not None
    assert doc["uid"] == original_teacher_data["uid"]
    assert doc["school_id"] == school_id
    assert doc["state"] == "active"
    assert doc["invite_id"] is None

    # 4. CRITICAL: Teacher profile and UID in teachers collection must NOT be modified or corrupted
    teacher_doc = mock_db.collection("teachers").document(teacher_id).get().to_dict()
    assert teacher_doc["uid"] == original_teacher_data["uid"]
    assert teacher_doc["email"] == original_teacher_data["email"]

    # 5. Verify audit log entry
    audit_docs = list(mock_db.collection("adminAuditLogs")._docs.values())
    link_audits = [a for a in audit_docs if a.get("action") == "membership.link"]
    assert len(link_audits) == 1
    assert link_audits[0]["target_id"] == teacher_id
    assert link_audits[0]["after_summary"]["school_id"] == school_id

    # 6. Verify idempotency: retry with same request_id returns identical result
    res_retry = authed_client.post("/api/admin/membership-links/commit", json={
        "request_id": "req_commit_001",
        "teacher_id": teacher_id,
        "school_id": school_id,
        "preview_token": preview["preview_token"],
        "expected_revision": preview["expected_revision"],
    })
    assert res_retry.status_code == 200
    assert res_retry.json()["membership"]["revision"] == 1

def test_commit_membership_link_mismatch_and_tampered_token(authed_client, mock_db):
    school_id, teacher_id, _ = setup_test_entities(mock_db, authed_client)

    # 1. Preview for teacher_id
    res_preview = authed_client.post("/api/admin/membership-links/preview", json={
        "teacher_id": teacher_id,
        "school_id": school_id,
    })
    preview = res_preview.json()

    # 2. Submit with different teacher_id -> 409 PREVIEW_MISMATCH
    res_mismatch = authed_client.post("/api/admin/membership-links/commit", json={
        "request_id": "req_mismatch_001",
        "teacher_id": "different_teacher_id",
        "school_id": school_id,
        "preview_token": preview["preview_token"],
        "expected_revision": preview["expected_revision"],
    })
    assert res_mismatch.status_code == 409
    assert res_mismatch.json()["code"] == "PREVIEW_MISMATCH"

    # 3. Tampered preview token -> 400 INVALID_PREVIEW_TOKEN
    tampered_token = preview["preview_token"][:-4] + "ffff"
    res_tampered = authed_client.post("/api/admin/membership-links/commit", json={
        "request_id": "req_tampered_001",
        "teacher_id": teacher_id,
        "school_id": school_id,
        "preview_token": tampered_token,
        "expected_revision": preview["expected_revision"],
    })
    assert res_tampered.status_code == 400
    assert res_tampered.json()["code"] == "INVALID_PREVIEW_TOKEN"

def test_commit_membership_link_stale_revision(authed_client, mock_db):
    school_id, teacher_id, _ = setup_test_entities(mock_db, authed_client)

    # Preview when revision is 0
    res_preview = authed_client.post("/api/admin/membership-links/preview", json={
        "teacher_id": teacher_id,
        "school_id": school_id,
    })
    preview = res_preview.json()

    # Meanwhile, membership document was already created/updated by another admin
    mock_db.collection("schoolMemberships").document(teacher_id).set({
        "schema_version": 1,
        "teacher_id": teacher_id,
        "uid": "uid_001",
        "school_id": school_id,
        "state": "active",
        "joined_at": "2026-10-22T05:00:00Z",
        "revision": 2,
        "updated_at": "2026-10-22T05:00:00Z",
    })

    # Commit with stale revision 0 -> 409 REVISION_CONFLICT
    res_stale = authed_client.post("/api/admin/membership-links/commit", json={
        "request_id": "req_stale_001",
        "teacher_id": teacher_id,
        "school_id": school_id,
        "preview_token": preview["preview_token"],
        "expected_revision": 0,
    })
    assert res_stale.status_code == 409
    assert res_stale.json()["code"] == "REVISION_CONFLICT"


def test_preview_and_commit_membership_link_already_active_same_school(authed_client, mock_db):
    school_id, teacher_id, _ = setup_test_entities(mock_db, authed_client)

    # Teacher already has active membership at the same school
    mock_db.collection("schoolMemberships").document(teacher_id).set({
        "schema_version": 1,
        "teacher_id": teacher_id,
        "uid": "uid_001",
        "school_id": school_id,
        "state": "active",
        "joined_at": "2026-10-22T05:00:00Z",
        "revision": 1,
        "updated_at": "2026-10-22T05:00:00Z",
    })

    # Preview should fail with ALREADY_AFFILIATED_SAME_SCHOOL
    res_prev = authed_client.post("/api/admin/membership-links/preview", json={
        "teacher_id": teacher_id,
        "school_id": school_id,
    })
    assert res_prev.status_code == 409
    assert res_prev.json()["code"] == "ALREADY_AFFILIATED_SAME_SCHOOL"


def test_preview_and_commit_membership_link_already_active_another_school(authed_client, mock_db):
    school_a_id, teacher_id, _ = setup_test_entities(mock_db, authed_client)

    # Create a second school B
    res_school_b = authed_client.post("/api/admin/schools", json={
        "name": "성수중학교",
        "region": "서울특별시 성동구",
    })
    assert res_school_b.status_code == 201
    school_b_id = res_school_b.json()["school"]["school_id"]

    # Teacher already has active membership at school A
    mock_db.collection("schoolMemberships").document(teacher_id).set({
        "schema_version": 1,
        "teacher_id": teacher_id,
        "uid": "uid_001",
        "school_id": school_a_id,
        "state": "active",
        "joined_at": "2026-10-22T05:00:00Z",
        "revision": 1,
        "updated_at": "2026-10-22T05:00:00Z",
    })

    # Preview linking to school B should fail with ALREADY_AFFILIATED_ANOTHER_SCHOOL
    res_prev = authed_client.post("/api/admin/membership-links/preview", json={
        "teacher_id": teacher_id,
        "school_id": school_b_id,
    })
    assert res_prev.status_code == 409
    assert res_prev.json()["code"] == "ALREADY_AFFILIATED_ANOTHER_SCHOOL"


def test_preview_and_commit_membership_link_previously_suspended_allowed(authed_client, mock_db):
    school_id, teacher_id, _ = setup_test_entities(mock_db, authed_client)

    # Teacher had a suspended membership
    mock_db.collection("schoolMemberships").document(teacher_id).set({
        "schema_version": 1,
        "teacher_id": teacher_id,
        "uid": "fb_uid_legacy_teacher_001",
        "school_id": school_id,
        "state": "suspended",
        "joined_at": "2026-10-01T00:00:00Z",
        "revision": 3,
        "updated_at": "2026-10-15T00:00:00Z",
    })

    # Preview should succeed with expected_revision: 3
    res_prev = authed_client.post("/api/admin/membership-links/preview", json={
        "teacher_id": teacher_id,
        "school_id": school_id,
    })
    assert res_prev.status_code == 200
    prev = res_prev.json()
    assert prev["current_state"] == "suspended"
    assert prev["expected_revision"] == 3

    # Commit should succeed and advance revision to 4
    res_commit = authed_client.post("/api/admin/membership-links/commit", json={
        "request_id": "req_suspended_reactivate_01",
        "teacher_id": teacher_id,
        "school_id": school_id,
        "preview_token": prev["preview_token"],
        "expected_revision": 3,
    })
    assert res_commit.status_code == 200
    assert res_commit.json()["membership"]["state"] == "active"
    assert res_commit.json()["membership"]["revision"] == 4

