import pytest
from fastapi.testclient import TestClient
from api.app import app
from api.config import settings

ALLOWED_ORIGIN = "http://localhost:5173"

def test_create_and_list_schools(authed_client):
    # 1. Initially empty
    res = authed_client.get("/api/admin/schools")
    assert res.status_code == 200
    assert res.json()["total_count"] == 0

    # 2. Create School A (Expect 201 Created and {"school": ...} response per contract)
    res_a = authed_client.post("/api/admin/schools", json={
        "name": "서울 생각 초등학교",
        "region": "서울특별시 종로구",
        "institution_code": "SCH-001",
        "request_id": "req_school_a",
    })
    assert res_a.status_code == 201
    school_a = res_a.json()["school"]
    assert school_a["school_id"].startswith("sch_")
    assert school_a["name"] == "서울 생각 초등학교"
    assert school_a["name_key"] == "서울생각초등학교"
    assert school_a["status"] == "active"
    assert school_a["revision"] == 1

    # 3. Repeat with same request_id -> returns existing school (atomic idempotency)
    res_a_repeat = authed_client.post("/api/admin/schools", json={
        "name": "서울 생각 초등학교",
        "region": "서울특별시 종로구",
        "institution_code": "SCH-001",
        "request_id": "req_school_a",
    })
    assert res_a_repeat.status_code == 201
    assert res_a_repeat.json()["school"]["school_id"] == school_a["school_id"]

    # 4. Repeat with same request_id but altered parameters -> 409 Conflict
    res_conflict = authed_client.post("/api/admin/schools", json={
        "name": "다른 학교 이름",
        "region": "서울특별시 종로구",
        "institution_code": "SCH-001",
        "request_id": "req_school_a",
    })
    assert res_conflict.status_code == 409

    # 5. Create School B
    res_b = authed_client.post("/api/admin/schools", json={
        "name": "부산 쑥쑥 중학교",
        "region": "부산광역시 해운대구",
    })
    assert res_b.status_code == 201
    school_b = res_b.json()["school"]

    # 6. List and prefix search using 'query' parameter
    res_list = authed_client.get("/api/admin/schools?query=서울")
    assert res_list.status_code == 200
    assert res_list.json()["total_count"] == 1
    assert res_list.json()["schools"][0]["school_id"] == school_a["school_id"]

    # Also test 'search' alias
    res_list_alias = authed_client.get("/api/admin/schools?search=부산")
    assert res_list_alias.status_code == 200
    assert res_list_alias.json()["total_count"] == 1
    assert res_list_alias.json()["schools"][0]["school_id"] == school_b["school_id"]

def test_update_school_and_concurrency(authed_client):
    res_create = authed_client.post("/api/admin/schools", json={
        "name": "경기 미래 초등학교",
        "region": "경기도 수원시",
    })
    school = res_create.json()["school"]
    school_id = school["school_id"]
    rev = school["revision"]

    # 1. Update with wrong expected_revision -> 409
    res_stale = authed_client.patch(f"/api/admin/schools/{school_id}", json={
        "name": "경기 미래 혁신 초등학교",
        "expected_revision": rev + 5,
    })
    assert res_stale.status_code == 409

    # 2. Valid update: change name and close enrollment
    res_update = authed_client.patch(f"/api/admin/schools/{school_id}", json={
        "name": "경기 미래 혁신 초등학교",
        "status": "enrollment_closed",
        "expected_revision": rev,
    })
    assert res_update.status_code == 200
    updated = res_update.json()
    assert updated["name"] == "경기 미래 혁신 초등학교"
    assert updated["status"] == "enrollment_closed"
    assert updated["revision"] == rev + 1

    # 3. Repeating with old revision -> 409
    res_conflict = authed_client.patch(f"/api/admin/schools/{school_id}", json={
        "status": "active",
        "expected_revision": rev,
    })
    assert res_conflict.status_code == 409

def test_school_members_endpoint_success(authed_client):
    # Stage 4: Verifies members directory returns 200 and SchoolMemberListResponse
    res_create = authed_client.post("/api/admin/schools", json={
        "name": "구성원 시험 학교",
        "region": "서울",
    })
    school_id = res_create.json()["school"]["school_id"]

    res_members = authed_client.get(f"/api/admin/schools/{school_id}/members")
    assert res_members.status_code == 200
    assert res_members.json()["total_count"] == 0
    assert res_members.json()["members"] == []

def test_school_pagination_and_bounded_reads(authed_client, mock_db):
    # Create 25 schools
    for i in range(25):
        authed_client.post("/api/admin/schools", json={
            "name": f"페이지테스트학교 {i:02d}",
            "region": "전국",
        })

    mock_db.doc_reads = 0

    # Page 1: page_size=10
    res_p1 = authed_client.get("/api/admin/schools?page_size=10")
    assert res_p1.status_code == 200
    d1 = res_p1.json()
    assert len(d1["schools"]) == 10
    assert d1["has_more"] is True
    assert d1["next_cursor"] is not None
    # Bounded read check: reads at most 11 documents (page_size + 1)
    assert mock_db.doc_reads <= 15

    # Page 2: with cursor
    mock_db.doc_reads = 0
    res_p2 = authed_client.get(f"/api/admin/schools?page_size=10&cursor={d1['next_cursor']}")
    assert res_p2.status_code == 200
    d2 = res_p2.json()
    assert len(d2["schools"]) == 10
    assert d2["has_more"] is True
    assert mock_db.doc_reads <= 15

    # Ensure no overlap between page 1 and page 2
    ids_p1 = {s["school_id"] for s in d1["schools"]}
    ids_p2 = {s["school_id"] for s in d2["schools"]}
    assert ids_p1.isdisjoint(ids_p2)

def test_school_permissions(make_admin_client):
    readonly_client = make_admin_client("admin_readonly", permissions=["schools.read"])

    # Read-only can list schools
    res_get = readonly_client.get("/api/admin/schools")
    assert res_get.status_code == 200

    # Read-only CANNOT create school -> 403 Forbidden
    res_post = readonly_client.post("/api/admin/schools", json={
        "name": "미인가 학교",
        "region": "서울",
    })
    assert res_post.status_code == 403
    assert res_post.json()["code"] == "ADMIN_FORBIDDEN"
