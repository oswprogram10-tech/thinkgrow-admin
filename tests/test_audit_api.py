import pytest

def test_audit_logging_and_sanitization(authed_client):
    # 1. School create
    res_school = authed_client.post("/api/admin/schools", json={
        "name": "수원 영통 초등학교",
        "region": "경기도 수원시",
    })
    assert res_school.status_code == 201
    school_id = res_school.json()["school"]["school_id"]

    # 2. Invite issue
    res_inv = authed_client.post(f"/api/admin/schools/{school_id}/invites", json={
        "max_uses": 25,
        "memo": "감사 시험용",
    })
    assert res_inv.status_code == 201
    invite_id = res_inv.json()["invite"]["invite_id"]
    raw_code = res_inv.json()["code"]

    # 3. List audit events
    res_audit = authed_client.get(f"/api/admin/audit-events?target_id={invite_id}")
    assert res_audit.status_code == 200
    events = res_audit.json()["events"]
    assert len(events) >= 1

    ev = events[0]
    assert ev["action"] == "invites.issue"
    assert ev["target_type"] == "invite"
    assert ev["target_id"] == invite_id
    assert ev["admin_uid"] == "admin_super"
    assert ev["result"] == "success"

    # CRITICAL: Verify sanitization (AT05)
    # Neither raw_code nor token_hash may appear anywhere in before_summary or after_summary
    after = ev.get("after_summary", {})
    assert raw_code not in str(after)
    assert "token_hash" not in after
    assert "code" not in after
    assert "raw_code" not in after

def test_audit_filtering_and_permissions(make_admin_client, authed_client):
    # Perform an action with super admin
    authed_client.post("/api/admin/schools", json={"name": "성남 분당 초등학교", "region": "경기도 성남시"})

    # Admin with audit.read can view
    auditor = make_admin_client("admin_auditor", permissions=["audit.read"])
    res = auditor.get("/api/admin/audit-events?action=schools.create")
    assert res.status_code == 200
    assert res.json()["total_count"] >= 1

    # Admin without audit.read receives 403 Forbidden
    no_audit = make_admin_client("admin_no_audit", permissions=["schools.read"])
    res_forbidden = no_audit.get("/api/admin/audit-events")
    assert res_forbidden.status_code == 403
    assert res_forbidden.json()["code"] == "ADMIN_FORBIDDEN"


def test_audit_events_show_operator_email(authed_client):
    authed_client.post("/api/admin/schools", json={"name": "이메일 표시 초등학교", "region": "경기도"})
    res = authed_client.get("/api/admin/audit-events?action=schools.create")
    assert res.status_code == 200
    ev = res.json()["events"][0]
    assert ev["admin_uid"] == "admin_super"
    assert ev["admin_email"] == "admin_super@thinkgrow.app"


def test_audit_events_skip_email_for_non_operator_actors(authed_client, mock_db):
    from api.repositories.audit import record_audit_event
    record_audit_event("system:join-request-expiry", "join_requests.expire", "join_request", "jr_x",
                       after_summary={"status": "expired"}, db=mock_db)
    record_audit_event("school_admin:sadm_1", "memberships.suspend", "school_membership", "t_1", db=mock_db)
    res = authed_client.get("/api/admin/audit-events")
    assert res.status_code == 200
    by_actor = {ev["admin_uid"]: ev for ev in res.json()["events"]}
    assert by_actor["system:join-request-expiry"]["admin_email"] is None
    assert by_actor["school_admin:sadm_1"]["admin_email"] is None
