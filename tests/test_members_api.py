import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from api.app import app
from api.repositories.schools import create_school
from tests.mock_firestore import MockDocumentSnapshot

def test_get_school_members_unauthorized():
    client = TestClient(app)
    res = client.get("/api/admin/schools/sch_nonexistent/members")
    assert res.status_code == 401

def test_get_school_members_forbidden(make_admin_client):
    no_perm_client = make_admin_client("admin_no_perm", permissions=["audit.read"])
    res = no_perm_client.get("/api/admin/schools/sch_nonexistent/members")
    assert res.status_code == 403

def test_get_school_members_not_found(authed_client):
    res = authed_client.get("/api/admin/schools/sch_nonexistent12345678/members")
    assert res.status_code == 404
    assert res.json()["code"] == "NOT_FOUND"

def test_get_school_members_empty(authed_client):
    res_school = authed_client.post("/api/admin/schools", json={
        "name": "구성원없는학교",
        "region": "서울특별시",
    })
    assert res_school.status_code == 201
    school_id = res_school.json()["school"]["school_id"]

    res_members = authed_client.get(f"/api/admin/schools/{school_id}/members")
    assert res_members.status_code == 200
    data = res_members.json()
    assert data["total_count"] == 0
    assert data["members"] == []
    assert data["has_more"] is False
    assert data["next_cursor"] is None

def test_get_school_members_pagination_and_school_isolation(authed_client, mock_db):
    # 1. Create School A and School B
    res_a = authed_client.post("/api/admin/schools", json={"name": "학교A", "region": "서울"})
    school_a_id = res_a.json()["school"]["school_id"]

    res_b = authed_client.post("/api/admin/schools", json={"name": "학교B", "region": "부산"})
    school_b_id = res_b.json()["school"]["school_id"]

    # 2. Add 5 members to School A, 2 members to School B
    members_coll = mock_db.collection("schoolMemberships")
    for i in range(1, 6):
        t_id = f"teacher_a_{i:02d}"
        joined = f"2026-10-22T05:{i:02d}:00Z"
        members_coll.document(t_id).set({
            "schema_version": 1,
            "teacher_id": t_id,
            "uid": f"uid_{t_id}",
            "school_id": school_a_id,
            "state": "active",
            "joined_at": joined,
            "invite_id": None,
            "display_name": f"교사A{i}",
            "masked_email": f"te***@school-a.kr",
            "revision": 1,
            "updated_at": joined,
            # Sensitive data that must NEVER leak to client
            "password_hash": "SUPER_SECRET_HASH",
            "auth_token": "SENSITIVE_BEARER_TOKEN",
            "raw_invite_code": "SECRET_CODE_PLAINTEXT",
        })

    for i in range(1, 3):
        t_id = f"teacher_b_{i:02d}"
        joined = f"2026-10-22T06:{i:02d}:00Z"
        members_coll.document(t_id).set({
            "schema_version": 1,
            "teacher_id": t_id,
            "uid": f"uid_{t_id}",
            "school_id": school_b_id,
            "state": "active",
            "joined_at": joined,
            "invite_id": None,
            "display_name": f"교사B{i}",
            "masked_email": f"te***@school-b.kr",
            "revision": 1,
            "updated_at": joined,
        })

    # 3. Query School A directory with page_size=2
    # Page 1
    res_p1 = authed_client.get(f"/api/admin/schools/{school_a_id}/members?page_size=2")
    assert res_p1.status_code == 200
    p1 = res_p1.json()
    assert p1["total_count"] == 5
    assert len(p1["members"]) == 2
    assert p1["has_more"] is True
    assert p1["next_cursor"] is not None
    # Joined at DESC -> teacher_a_05, teacher_a_04
    assert p1["members"][0]["teacher_id"] == "teacher_a_05"
    assert p1["members"][1]["teacher_id"] == "teacher_a_04"

    # Strictly check projection: no leaked sensitive fields!
    for m in p1["members"]:
        assert m["school_id"] == school_a_id
        assert "password_hash" not in m
        assert "auth_token" not in m
        assert "raw_invite_code" not in m
        assert set(m.keys()) == {"teacher_id", "school_id", "state", "display_name", "masked_email", "joined_at", "revision"}

    # Page 2
    cursor_1 = p1["next_cursor"]
    res_p2 = authed_client.get(f"/api/admin/schools/{school_a_id}/members?page_size=2&cursor={cursor_1}")
    assert res_p2.status_code == 200
    p2 = res_p2.json()
    assert p2["total_count"] == 5
    assert len(p2["members"]) == 2
    assert p2["has_more"] is True
    assert p2["members"][0]["teacher_id"] == "teacher_a_03"
    assert p2["members"][1]["teacher_id"] == "teacher_a_02"

    # Page 3
    cursor_2 = p2["next_cursor"]
    res_p3 = authed_client.get(f"/api/admin/schools/{school_a_id}/members?page_size=2&cursor={cursor_2}")
    assert res_p3.status_code == 200
    p3 = res_p3.json()
    assert p3["total_count"] == 5
    assert len(p3["members"]) == 1
    assert p3["has_more"] is False
    assert p3["next_cursor"] is None
    assert p3["members"][0]["teacher_id"] == "teacher_a_01"

    # Verify no members from School B were mixed into School A
    all_seen = [m["teacher_id"] for m in p1["members"] + p2["members"] + p3["members"]]
    assert len(all_seen) == 5
    assert all(tid.startswith("teacher_a_") for tid in all_seen)

    # 4. School B query: exactly 2 members
    res_b_query = authed_client.get(f"/api/admin/schools/{school_b_id}/members")
    assert res_b_query.status_code == 200
    b_data = res_b_query.json()
    assert b_data["total_count"] == 2
    assert len(b_data["members"]) == 2
    assert all(m["teacher_id"].startswith("teacher_b_") for m in b_data["members"])
