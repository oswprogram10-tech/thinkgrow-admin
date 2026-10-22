import json
import os
import re
import pytest
import jsonschema

CONTRACTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "contracts"))

def load_schema(filename: str) -> dict:
    filepath = os.path.join(CONTRACTS_DIR, filename)
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)

def test_schools_schema_validation():
    schema = load_schema("schools.schema.json")
    valid_doc = {
        "schema_version": 1,
        "school_id": "school_abcdef1234567890",
        "name": "서울동마중학교",
        "name_key": "서울동마중학교",
        "region": "서울특별시 성동구",
        "institution_code": "SCH-12345",
        "status": "active",
        "created_at": "2026-10-22T05:00:00Z",
        "updated_at": "2026-10-22T05:00:00Z",
        "revision": 1,
    }
    jsonschema.validate(instance=valid_doc, schema=schema)

    # Missing required field
    with pytest.raises(jsonschema.ValidationError):
        invalid_doc = valid_doc.copy()
        del invalid_doc["name"]
        jsonschema.validate(instance=invalid_doc, schema=schema)

    # Illegal status
    with pytest.raises(jsonschema.ValidationError):
        invalid_doc = valid_doc.copy()
        invalid_doc["status"] = "deleted"
        jsonschema.validate(instance=invalid_doc, schema=schema)

def test_school_invites_schema_validation():
    schema = load_schema("school-invites.schema.json")
    valid_doc = {
        "schema_version": 1,
        "invite_id": "invite_abcdef1234567890",
        "school_id": "school_abcdef1234567890",
        "token_hash": "a" * 64,
        "hash_version": "sha256-v1",
        "status": "active",
        "expires_at": "2026-11-22T05:00:00Z",
        "max_uses": 100,
        "successful_uses": 5,
        "reserved_uses": 2,
        "created_by_admin_uid": "admin_uid_123",
        "generation": 1,
        "revision": 3,
        "created_at": "2026-10-22T05:00:00Z",
        "updated_at": "2026-10-22T05:00:00Z",
    }
    jsonschema.validate(instance=valid_doc, schema=schema)

    # Negative counter must fail
    with pytest.raises(jsonschema.ValidationError):
        invalid_doc = valid_doc.copy()
        invalid_doc["successful_uses"] = -1
        jsonschema.validate(instance=invalid_doc, schema=schema)

def test_teacher_join_requests_schema_validation():
    schema = load_schema("teacher-join-requests.schema.json")
    valid_doc = {
        "schema_version": 1,
        "request_id": "req_1234567890abcdef",
        "school_id": "school_abcdef1234567890",
        "invite_id": "invite_abcdef1234567890",
        "invite_generation": 1,
        "name": "홍길동",
        "email": "teacher@dongma.ms.kr",
        "email_hash": "b" * 64,
        "applicant_key_hash": "c" * 64,
        "status": "pending",
        "request_expires_at": "2026-10-29T05:00:00Z",
        "approval_expires_at": None,
        "approval_revision": None,
        "decided_by_admin_uid": None,
        "decided_at": None,
        "public_reason": None,
        "internal_note": None,
        "capacity_reserved": False,
        "completed_teacher_id": None,
        "revision": 1,
        "created_at": "2026-10-22T05:00:00Z",
        "updated_at": "2026-10-22T05:00:00Z",
    }
    jsonschema.validate(instance=valid_doc, schema=schema)

    # CRITICAL: Schema MUST reject 'password' field in join requests!
    with pytest.raises(jsonschema.ValidationError):
        invalid_doc = valid_doc.copy()
        invalid_doc["password"] = "secret1234!"
        jsonschema.validate(instance=invalid_doc, schema=schema)

    # Status must strictly match the 8 permitted states (no 'failed' in teacherJoinRequests)
    expected_statuses = {"pending", "approved", "completing", "completed", "rejected", "withdrawn", "expired", "revoked"}
    assert set(schema["properties"]["status"]["enum"]) == expected_statuses

def test_school_memberships_schema_validation():
    schema = load_schema("school-memberships.schema.json")
    valid_doc = {
        "schema_version": 1,
        "teacher_id": "teacher_abc1234567890",
        "uid": "uid_teacher_123456",
        "school_id": "school_1234567890123456",
        "state": "active",
        "joined_at": "2026-10-22T05:00:00Z",
        "invite_id": None,
        "display_name": "김선생",
        "masked_email": "te***@school.kr",
        "revision": 1,
        "updated_at": "2026-10-22T05:00:00Z",
    }
    jsonschema.validate(instance=valid_doc, schema=schema)

    # Invalid state
    with pytest.raises(jsonschema.ValidationError):
        invalid_doc = valid_doc.copy()
        invalid_doc["state"] = "unknown_state"
        jsonschema.validate(instance=invalid_doc, schema=schema)

    # Additional forbidden properties (e.g. passwords or auth tokens)
    with pytest.raises(jsonschema.ValidationError):
        invalid_doc = valid_doc.copy()
        invalid_doc["password"] = "secret12345678"
        jsonschema.validate(instance=invalid_doc, schema=schema)

def test_admin_users_and_sessions_schema_validation():
    user_schema = load_schema("admin-users.schema.json")
    session_schema = load_schema("admin-sessions.schema.json")

    valid_user = {
        "schema_version": 1,
        "uid": "admin_uid_777",
        "email": "superadmin@thinkgrow.app",
        "active": True,
        "permissions": ["schools.read", "schools.write", "invites.issue"],
        "revision": 1,
        "created_at": "2026-10-22T05:00:00Z",
        "updated_at": "2026-10-22T05:00:00Z",
    }
    jsonschema.validate(instance=valid_user, schema=user_schema)

    valid_session = {
        "schema_version": 1,
        "session_hash": "d" * 64,
        "uid": "admin_uid_777",
        "purpose": "admin",
        "csrf_hash": "e" * 64,
        "auth_time": 1729570000,
        "expires_at": "2026-10-22T06:00:00Z",
        "revoked": False,
        "created_at": "2026-10-22T05:00:00Z",
        "last_seen_at": "2026-10-22T05:00:00Z",
    }
    jsonschema.validate(instance=valid_session, schema=session_schema)

    # purpose MUST be 'admin'
    with pytest.raises(jsonschema.ValidationError):
        invalid_session = valid_session.copy()
        invalid_session["purpose"] = "teacher"
        jsonschema.validate(instance=invalid_session, schema=session_schema)

    # auth_time must be required
    with pytest.raises(jsonschema.ValidationError):
        invalid_session = valid_session.copy()
        del invalid_session["auth_time"]
        jsonschema.validate(instance=invalid_session, schema=session_schema)

def test_legacy_teacher_signup_policy_preservation():
    """R06: Verifies that teacher signup contract preserves legacy 12+ char password and 201 response."""
    spec = load_schema("teacher-signup-api-spec.json")
    register_endpoint = spec["properties"]["endpoints"]["properties"]["POST /api/essay/register"]

    # Minimum password length must be at least 12 characters (legacy identity.py:286 policy)
    req_pass_schema = register_endpoint["request"]["properties"]["password"]
    assert req_pass_schema["minLength"] == 12, "Password minLength must be 12 to preserve legacy security policy"

    # Response status must be 201 Created
    resp = register_endpoint["response"]
    assert resp["status"] == 201, "Register response status must be 201 Created matching legacy API"

    # Must preserve legacy fields: id, name, recovery_code
    body_props = resp["body"]["properties"]
    assert "id" in body_props
    assert "name" in body_props
    assert "recovery_code" in body_props
    assert set(resp["body"]["required"]) >= {"success", "id", "name", "recovery_code", "school_id", "school_name"}

def test_error_response_schema_validation():
    schema = load_schema("error-response.schema.json")
    valid_err = {
        "code": "UNAUTHENTICATED",
        "message": "인증 세션이 없습니다.",
        "retryable": False,
    }
    jsonschema.validate(instance=valid_err, schema=schema)

def test_admin_audit_logs_schema_validation():
    schema = load_schema("admin-audit-logs.schema.json")
    valid_log = {
        "schema_version": 1,
        "event_id": "aud_1234567890abcdef",
        "admin_uid": "admin_uid_777",
        "action": "invites.issue",
        "target_type": "invite",
        "target_id": "inv_1234567890abcdef",
        "before_summary": None,
        "after_summary": {"generation": 1, "max_uses": 50},
        "result": "success",
        "request_id": "req_op_1",
        "timestamp": "2026-10-22T05:00:00Z",
    }
    jsonschema.validate(instance=valid_log, schema=schema)

    # Missing event_id must fail
    with pytest.raises(jsonschema.ValidationError):
        invalid_log = valid_log.copy()
        del invalid_log["event_id"]
        jsonschema.validate(instance=invalid_log, schema=schema)

def test_admin_operation_requests_schema_validation():
    schema = load_schema("admin-operation-requests.schema.json")
    valid_op = {
        "schema_version": 1,
        "request_id": "req_op_1",
        "admin_uid": "admin_uid_777",
        "operation": "schools.create",
        "fingerprint": "f" * 64,
        "result_id": "sch_1234567890abcdef",
        "status": "completed",
        "created_at": "2026-10-22T05:00:00Z",
        "updated_at": "2026-10-22T05:00:00Z",
    }
    jsonschema.validate(instance=valid_op, schema=schema)

    # Disallowed operation must fail
    with pytest.raises(jsonschema.ValidationError):
        invalid_op = valid_op.copy()
        invalid_op["operation"] = "arbitrary.delete"
        jsonschema.validate(instance=invalid_op, schema=schema)


def test_admin_api_spec_route_conformance():
    """
    P1 API Contract Conformance Test:
    Verifies that all endpoints specified in admin-api-spec.json match the FastAPI implementation.
    """
    from api.app import app
    spec = load_schema("admin-api-spec.json")
    endpoints = spec["properties"]["endpoints"]["properties"]

    # Collect FastAPI routes
    registered_routes = {}
    for route in app.routes:
        if hasattr(route, "methods") and hasattr(route, "path"):
            for m in route.methods:
                if m != "HEAD":
                    key = f"{m} {route.path}"
                    registered_routes[key] = route

    for endpoint_key, endpoint_def in endpoints.items():
        # Handle parameterized path like {id} vs {school_id} / {invite_id} / {request_id}
        norm_key = re.sub(r'\{[A-Za-z0-9_]+\}', '{id}', endpoint_key)
        # Check if route registered directly or by parameter substitution
        matched_route = None
        for r_key, r_obj in registered_routes.items():
            gen_key = re.sub(r'\{[A-Za-z0-9_]+\}', '{id}', r_key)
            if gen_key == norm_key:
                matched_route = r_obj
                break

        assert matched_route is not None, f"Endpoint {endpoint_key} from admin-api-spec.json is not implemented in app.routes"

        # If spec defines response status code, verify
        if "response" in endpoint_def and "status" in endpoint_def["response"]:
            expected_status = endpoint_def["response"]["status"]
            if hasattr(matched_route, "status_code") and matched_route.status_code is not None:
                assert matched_route.status_code == expected_status, (
                    f"Status code mismatch for {endpoint_key}: expected {expected_status}, got {matched_route.status_code}"
                )

        if endpoint_key in {
            "GET /api/admin/schools",
            "GET /api/admin/join-requests",
            "GET /api/admin/audit-events",
            "GET /api/admin/schools/{school_id}/members",
        }:
            request_query = endpoint_def["request"]["query"]
            response_body = endpoint_def["response"]["body"]
            assert "cursor" in request_query
            assert "page" not in request_query
            assert {"next_cursor", "has_more", "page_size"}.issubset(response_body["required"])
            assert "next_cursor" in response_body["properties"]
            assert "has_more" in response_body["properties"]

            route_query_names = {parameter.name for parameter in matched_route.dependant.query_params}
            assert "cursor" in route_query_names
            assert "page" not in route_query_names
            response_model = matched_route.response_model
            model_fields = getattr(response_model, "model_fields", None)
            if model_fields is None:
                model_fields = getattr(response_model, "__fields__", {})
            assert {"next_cursor", "has_more", "page_size"}.issubset(model_fields)
            assert "page" not in model_fields
