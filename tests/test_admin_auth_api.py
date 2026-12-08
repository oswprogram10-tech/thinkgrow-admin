import time
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from api.app import app
from api.config import Settings, settings
from api.auth.firebase_auth import set_custom_token_verifier, set_custom_user_getter
from api.auth.security import derive_csrf_token, generate_secure_token, hash_token
from api.repositories.admin_users import create_or_update_admin_user
from api.repositories.firestore import set_custom_db
from tests.mock_firestore import MockFirestoreClient

@pytest.fixture(autouse=True)
def setup_test_environment():
    # Inject in-memory Firestore client
    mock_db = MockFirestoreClient()
    set_custom_db(mock_db)

    # In-memory mock token verifier
    # Uses current timestamp for auth_time to simulate fresh authentication
    def mock_verifier(token: str, check_revoked: bool = True):
        now_ts = int(time.time())
        if token == "token_admin_active_1":
            return {"uid": "admin_active_1", "email": "admin1@thinkgrow.app", "auth_time": now_ts}
        elif token == "token_admin_active_2":
            return {"uid": "admin_active_2", "email": "admin2@thinkgrow.app", "auth_time": now_ts}
        elif token == "token_admin_inactive":
            return {"uid": "admin_inactive", "email": "inactive@thinkgrow.app", "auth_time": now_ts}
        elif token == "token_teacher":
            return {"uid": "teacher_uid", "email": "teacher@school.kr", "auth_time": now_ts}
        elif token == "token_student":
            return {"uid": "student_uid", "email": "student@school.kr", "auth_time": now_ts}
        elif token == "token_stale_auth_time":
            return {"uid": "admin_active_1", "email": "admin1@thinkgrow.app", "auth_time": now_ts - 1800} # 30 min ago
        elif token == "token_future_auth_time":
            return {"uid": "admin_active_1", "email": "admin1@thinkgrow.app", "auth_time": now_ts + 300} # 5 min in future
        else:
            from api.models.errors import UnauthenticatedException
            raise UnauthenticatedException("유효하지 않은 Firebase 인증 토큰입니다.")

    set_custom_token_verifier(mock_verifier)

    # In-memory mock Firebase Auth user getter (R02)
    user_state = {
        "admin_active_1": {"uid": "admin_active_1", "disabled": False, "tokens_valid_after_timestamp": 0},
        "admin_active_2": {"uid": "admin_active_2", "disabled": False, "tokens_valid_after_timestamp": 0},
        "admin_inactive": {"uid": "admin_inactive", "disabled": False, "tokens_valid_after_timestamp": 0},
        "teacher_uid": {"uid": "teacher_uid", "disabled": False, "tokens_valid_after_timestamp": 0},
        "student_uid": {"uid": "student_uid", "disabled": False, "tokens_valid_after_timestamp": 0},
    }

    def mock_user_getter(uid: str):
        return user_state.get(uid)

    set_custom_user_getter(mock_user_getter)

    # Register admin users in adminUsers
    create_or_update_admin_user(
        uid="admin_active_1",
        email="admin1@thinkgrow.app",
        active=True,
        permissions=["schools.read", "schools.write", "invites.issue", "join_requests.read", "join_requests.decide"],
    )
    create_or_update_admin_user(
        uid="admin_active_2",
        email="admin2@thinkgrow.app",
        active=True,
        permissions=["schools.read", "invites.issue"],
    )
    create_or_update_admin_user(
        uid="admin_inactive",
        email="inactive@thinkgrow.app",
        active=False,
        permissions=["schools.read"],
    )

    yield {"db": mock_db, "user_state": user_state}

    # Clean up
    set_custom_db(None)
    set_custom_token_verifier(None)
    set_custom_user_getter(None)

@pytest.fixture
def client():
    return TestClient(app)

ALLOWED_ORIGIN = settings.allowed_origins[0]

# --- 1. Health Check Test ---
def test_health_check(client):
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert "firebase_project_id" in data

    # Also test /api/health (R07)
    res_api = client.get("/api/health")
    assert res_api.status_code == 200
    assert res_api.json()["status"] == "ok"

# --- 2. Active Admin Login & Session Issuance ---
def test_active_admin_login_success(client):
    res = client.post(
        "/api/admin/session",
        json={"id_token": "token_admin_active_1"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["admin"]["uid"] == "admin_active_1"
    assert data["admin"]["email"] == "admin1@thinkgrow.app"
    assert "schools.read" in data["admin"]["permissions"]
    assert "csrf_token" in data
    assert len(data["csrf_token"]) > 20

    # Verify __session cookie is issued
    cookie = res.cookies.get(settings.cookie_name)
    assert cookie is not None

    # Verify CSRF token is derived from session cookie (R03)
    assert data["csrf_token"] == derive_csrf_token(cookie)

    # Verify Cache-Control header
    assert "no-store" in res.headers.get("Cache-Control", "")

# --- 3. Recent Login Enforcement (R02) ---
def test_stale_auth_time_rejected(client):
    res = client.post(
        "/api/admin/session",
        json={"id_token": "token_stale_auth_time"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert res.status_code == 401
    data = res.json()
    assert data["code"] == "UNAUTHENTICATED"
    assert "최근 로그인 정보가 만료" in data["message"]

def test_future_auth_time_rejected(client):
    res = client.post(
        "/api/admin/session",
        json={"id_token": "token_future_auth_time"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert res.status_code == 401
    data = res.json()
    assert data["code"] == "UNAUTHENTICATED"
    assert "미래 인증 시각" in data["message"]

# --- 4. Unregistered Auth Account Rejection ---
def test_unregistered_teacher_or_student_rejected(client):
    res = client.post(
        "/api/admin/session",
        json={"id_token": "token_teacher"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert res.status_code == 403
    data = res.json()
    assert data["code"] == "ADMIN_NOT_ACTIVE"
    assert "교사/학생 계정은 관리자 로그인이 불가합니다" in data["message"]
    assert settings.cookie_name not in res.cookies

# --- 5. Inactive Admin Account Rejection ---
def test_inactive_admin_rejected(client):
    res = client.post(
        "/api/admin/session",
        json={"id_token": "token_admin_inactive"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert res.status_code == 403
    data = res.json()
    assert data["code"] == "ADMIN_NOT_ACTIVE"

# --- 6. Invalid / Unknown ID Token Rejection ---
def test_invalid_id_token_rejected(client):
    res = client.post(
        "/api/admin/session",
        json={"id_token": "completely_fake_token"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert res.status_code == 401
    assert res.json()["code"] == "UNAUTHENTICATED"

# --- 7. Mutating Request Origin Verification ---
def test_login_origin_mismatch_rejected(client):
    res = client.post(
        "/api/admin/session",
        json={"id_token": "token_admin_active_1"},
        headers={"Origin": "https://malicious-website.com"},
    )
    assert res.status_code == 403
    assert res.json()["code"] == "ORIGIN_MISMATCH"

# --- 8. GET /api/admin/session and Multi-Tab CSRF (R03) ---
def test_multi_tab_csrf_consistency(client):
    # Login
    login_res = client.post(
        "/api/admin/session",
        json={"id_token": "token_admin_active_1"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    cookie = login_res.cookies.get(settings.cookie_name)
    initial_csrf = login_res.json()["csrf_token"]
    client.cookies.set(settings.cookie_name, cookie)

    # Tab A fetches session
    tab_a_res = client.get("/api/admin/session")
    assert tab_a_res.status_code == 200
    tab_a_csrf = tab_a_res.json()["csrf_token"]

    # Tab B fetches session
    tab_b_res = client.get("/api/admin/session")
    assert tab_b_res.status_code == 200
    tab_b_csrf = tab_b_res.json()["csrf_token"]

    # Both tabs receive identical CSRF tokens matching initial login token (R03)
    assert tab_a_csrf == initial_csrf
    assert tab_b_csrf == initial_csrf

    # Tab A uses its CSRF token to logout
    logout_res = client.post(
        "/api/admin/logout",
        headers={"Origin": ALLOWED_ORIGIN, "X-CSRF-Token": tab_a_csrf},
    )
    assert logout_res.status_code == 200
    assert logout_res.json()["success"] is True

    # Tab B's next request is properly revoked!
    tab_b_after = client.get("/api/admin/session")
    assert tab_b_after.status_code == 401
    assert tab_b_after.json()["code"] == "SESSION_REVOKED"

# --- 9. Firebase Auth Account Disabled Blocks Existing Session (R02) ---
def test_firebase_disabled_user_blocks_existing_session(client, setup_test_environment):
    user_state = setup_test_environment["user_state"]

    # Login
    login_res = client.post(
        "/api/admin/session",
        json={"id_token": "token_admin_active_1"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    cookie = login_res.cookies.get(settings.cookie_name)
    client.cookies.set(settings.cookie_name, cookie)

    # Session active initially
    assert client.get("/api/admin/session").status_code == 200

    # Firebase Auth user is disabled!
    user_state["admin_active_1"]["disabled"] = True

    # Existing session MUST be blocked with 403!
    res_after_disable = client.get("/api/admin/session")
    assert res_after_disable.status_code == 403
    assert res_after_disable.json()["code"] == "ADMIN_NOT_ACTIVE"
    assert "Firebase 인증 계정이 비활성화" in res_after_disable.json()["message"]

# --- 10. Firebase Auth Refresh Tokens Revocation Blocks Session (R02) ---
def test_firebase_token_revocation_blocks_existing_session(client, setup_test_environment):
    user_state = setup_test_environment["user_state"]

    # Login
    login_res = client.post(
        "/api/admin/session",
        json={"id_token": "token_admin_active_1"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    cookie = login_res.cookies.get(settings.cookie_name)
    client.cookies.set(settings.cookie_name, cookie)

    # Session active initially
    assert client.get("/api/admin/session").status_code == 200

    # Revoke tokens in Firebase Auth (timestamp set to future of session creation)
    user_state["admin_active_1"]["tokens_valid_after_timestamp"] = int(time.time()) + 10

    # Existing session MUST be rejected as revoked!
    res_after_revoke = client.get("/api/admin/session")
    assert res_after_revoke.status_code == 401
    assert res_after_revoke.json()["code"] == "SESSION_REVOKED"

# --- 11. Leak-Free Validation Error Details (R05) ---
def test_validation_error_does_not_leak_input_tokens(client):
    secret_marker = "TG_SUPER_SECRET_VALUE_12345"
    # Send short token with secret marker (fails min_length=10)
    res = client.post(
        "/api/admin/session",
        json={"id_token": "SHORT"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert res.status_code == 400
    assert "input" not in res.text

    # Send malformed payload with secret marker in unexpected field
    res_malformed = client.post(
        "/api/admin/session",
        json={"id_token": 12345, "secret_key": secret_marker},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert res_malformed.status_code == 400
    assert secret_marker not in res_malformed.text
    details = res_malformed.json().get("details", {})
    assert "errors" in details
    for err in details["errors"]:
        assert "input" not in err

# --- 12. Fail-Closed Settings Validation (R04) ---
def test_fail_closed_production_settings_rejects_emulators():
    env_bad = {
        "APP_ENV": "production",
        "FIREBASE_PROJECT_ID": "real-project-name",
        "FIREBASE_AUTH_EMULATOR_HOST": "127.0.0.1:9099",
        "COOKIE_SECURE": "true",
        "ALLOWED_ORIGINS": "https://admin.thinkgrow.app",
    }
    with pytest.raises(ValueError, match="에뮬레이터"):
        Settings(override_env=env_bad)

def test_fail_closed_production_settings_rejects_demo_project():
    env_bad = {
        "APP_ENV": "production",
        "FIREBASE_PROJECT_ID": "demo-test-project",
        "COOKIE_SECURE": "true",
        "ALLOWED_ORIGINS": "https://admin.thinkgrow.app",
    }
    with pytest.raises(ValueError, match="demo-"):
        Settings(override_env=env_bad)

def test_fail_closed_production_settings_requires_membership_secret():
    env = {
        "APP_ENV": "production",
        "FIREBASE_PROJECT_ID": "schoolclassscorecheck",
        "FIRESTORE_DATABASE_ID": "thinkgrow-school-registry",
        "TEACHER_DIRECTORY_URL": "https://think-grow-api-hsadavgjkq-uc.a.run.app",
        "TEACHER_DIRECTORY_SERVICE_ACCOUNT_EMAIL": "think-grow-admin-api-sa@schoolclassscorecheck.iam.gserviceaccount.com",
        "TEACHER_APP_SERVICE_ACCOUNT_EMAIL": "think-grow-api-sa@schoolclassscorecheck.iam.gserviceaccount.com",
        "ADMIN_SERVICE_AUDIENCE": "https://thinkgrow-admin-api-hsadavgjkq-uc.a.run.app",
        "COOKIE_SECURE": "true",
        "ALLOWED_ORIGINS": "https://admin.thinkgrow.app",
    }
    with pytest.raises(ValueError, match="MEMBERSHIP_PREVIEW_SECRET"):
        Settings(override_env=env)

def test_fail_closed_production_settings_rejects_short_membership_secret():
    env = {
        "APP_ENV": "production",
        "FIREBASE_PROJECT_ID": "schoolclassscorecheck",
        "FIRESTORE_DATABASE_ID": "thinkgrow-school-registry",
        "TEACHER_DIRECTORY_URL": "https://think-grow-api-hsadavgjkq-uc.a.run.app",
        "TEACHER_DIRECTORY_SERVICE_ACCOUNT_EMAIL": "think-grow-admin-api-sa@schoolclassscorecheck.iam.gserviceaccount.com",
        "TEACHER_APP_SERVICE_ACCOUNT_EMAIL": "think-grow-api-sa@schoolclassscorecheck.iam.gserviceaccount.com",
        "ADMIN_SERVICE_AUDIENCE": "https://thinkgrow-admin-api-hsadavgjkq-uc.a.run.app",
        "COOKIE_SECURE": "true",
        "ALLOWED_ORIGINS": "https://admin.thinkgrow.app",
        "MEMBERSHIP_PREVIEW_SECRET": "too-short",
    }
    with pytest.raises(ValueError, match="32바이트"):
        Settings(override_env=env)

def test_production_settings_accepts_secret_manager_value():
    env = {
        "APP_ENV": "production",
        "FIREBASE_PROJECT_ID": "schoolclassscorecheck",
        "FIRESTORE_DATABASE_ID": "thinkgrow-school-registry",
        "TEACHER_DIRECTORY_URL": "https://think-grow-api-hsadavgjkq-uc.a.run.app",
        "TEACHER_DIRECTORY_SERVICE_ACCOUNT_EMAIL": "think-grow-admin-api-sa@schoolclassscorecheck.iam.gserviceaccount.com",
        "TEACHER_APP_SERVICE_ACCOUNT_EMAIL": "think-grow-api-sa@schoolclassscorecheck.iam.gserviceaccount.com",
        "ADMIN_SERVICE_AUDIENCE": "https://thinkgrow-admin-api-hsadavgjkq-uc.a.run.app",
        "COOKIE_SECURE": "true",
        "ALLOWED_ORIGINS": "https://admin.thinkgrow.app",
        "MEMBERSHIP_PREVIEW_SECRET": "x" * 32,
    }
    assert Settings(override_env=env).membership_preview_secret == "x" * 32

def test_production_settings_accept_new_and_old_admin_addresses_during_the_move():
    # 도메인 계획 D-5: 운영 ALLOWED_ORIGINS는 옮기는 동안 새 주소와 옛 주소를 함께 둔다.
    env = {
        "APP_ENV": "production",
        "FIREBASE_PROJECT_ID": "schoolclassscorecheck",
        "FIRESTORE_DATABASE_ID": "thinkgrow-school-registry",
        "TEACHER_DIRECTORY_URL": "https://think-grow-api-hsadavgjkq-uc.a.run.app",
        "TEACHER_DIRECTORY_SERVICE_ACCOUNT_EMAIL": "think-grow-admin-api-sa@schoolclassscorecheck.iam.gserviceaccount.com",
        "TEACHER_APP_SERVICE_ACCOUNT_EMAIL": "think-grow-api-sa@schoolclassscorecheck.iam.gserviceaccount.com",
        "ADMIN_SERVICE_AUDIENCE": "https://thinkgrow-admin-api-hsadavgjkq-uc.a.run.app",
        "COOKIE_SECURE": "true",
        "ALLOWED_ORIGINS": "https://admin.thinkgrow.kr,https://thinkgrow-admin-schoolclassscorecheck.web.app",
        "MEMBERSHIP_PREVIEW_SECRET": "x" * 32,
    }
    production = Settings(override_env=env)
    assert production.allowed_origins == ["https://admin.thinkgrow.kr",
                                          "https://thinkgrow-admin-schoolclassscorecheck.web.app"]
    from api.auth.security import is_origin_allowed
    assert is_origin_allowed("https://admin.thinkgrow.kr", production.allowed_origins)
    assert is_origin_allowed("https://thinkgrow-admin-schoolclassscorecheck.web.app", production.allowed_origins)
    # The teacher app's public address is a different site and never calls the admin API.
    assert not is_origin_allowed("https://thinkgrow.kr", production.allowed_origins)
    assert not is_origin_allowed("https://admin.thinkgrow.kr.evil.example", production.allowed_origins)


def test_production_settings_rejects_default_firestore_database():
    env = {
        "APP_ENV": "production",
        "FIREBASE_PROJECT_ID": "schoolclassscorecheck",
        "FIRESTORE_DATABASE_ID": "(default)",
        "COOKIE_SECURE": "true",
        "ALLOWED_ORIGINS": "https://admin.thinkgrow.app",
        "MEMBERSHIP_PREVIEW_SECRET": "x" * 32,
    }
    with pytest.raises(ValueError, match="전용 데이터베이스"):
        Settings(override_env=env)

def test_production_settings_requires_teacher_directory_bridge():
    env = {
        "APP_ENV": "production",
        "FIREBASE_PROJECT_ID": "schoolclassscorecheck",
        "FIRESTORE_DATABASE_ID": "thinkgrow-school-registry",
        "COOKIE_SECURE": "true",
        "ALLOWED_ORIGINS": "https://admin.thinkgrow.app",
        "MEMBERSHIP_PREVIEW_SECRET": "x" * 32,
    }
    with pytest.raises(ValueError, match="교사 디렉터리 API"):
        Settings(override_env=env)

def test_fail_closed_development_settings_rejects_real_project():
    env_bad = {
        "APP_ENV": "development",
        "FIREBASE_PROJECT_ID": "schoolclassscorecheck",
    }
    with pytest.raises(ValueError, match="demo-"):
        Settings(override_env=env_bad)

# --- 13. Future Stage Stubs return 501 Not Implemented ---
def test_future_routes_not_implemented(client):
    login_res = client.post(
        "/api/admin/session",
        json={"id_token": "token_admin_active_1"},
        headers={"Origin": ALLOWED_ORIGIN},
    )
    cookie = login_res.cookies.get(settings.cookie_name)
    client.cookies.set(settings.cookie_name, cookie)

    # In Stage 4, membership-links endpoints are implemented and validate required fields
    res_preview = client.post(
        "/api/admin/membership-links/preview",
        json={},
        headers={"Origin": ALLOWED_ORIGIN, "x-csrf-token": login_res.json()["csrf_token"]},
    )
    assert res_preview.status_code == 400
    assert res_preview.json()["code"] == "INVALID_REQUEST"
