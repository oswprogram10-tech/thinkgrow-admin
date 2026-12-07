import time
import pytest
from fastapi.testclient import TestClient
from api.app import app
from api.config import settings
from api.auth.firebase_auth import set_custom_token_verifier, set_custom_user_getter
from api.repositories.admin_users import create_or_update_admin_user
from api.repositories.firestore import set_custom_db
from tests.mock_firestore import MockFirestoreClient

ALLOWED_ORIGIN = "http://localhost:5173"

@pytest.fixture
def mock_db():
    client = MockFirestoreClient()
    set_custom_db(client)
    yield client
    # Remove the stand-in again, so a later test (e.g. the live emulator suite) gets the real client.
    set_custom_db(None)

@pytest.fixture
def auth_mock(mock_db):
    user_state = {}

    def mock_verifier(token: str, check_revoked: bool = True):
        now_ts = int(time.time())
        if token.startswith("token_"):
            uid = token.replace("token_", "")
            email = f"{uid}@thinkgrow.app"
            if uid not in user_state:
                user_state[uid] = {"uid": uid, "disabled": False, "tokens_valid_after_timestamp": 0}
            return {"uid": uid, "email": email, "auth_time": now_ts}
        from api.models.errors import UnauthenticatedException
        raise UnauthenticatedException("유효하지 않은 Firebase 인증 토큰입니다.")

    def mock_user_getter(uid: str):
        return user_state.get(uid)

    set_custom_token_verifier(mock_verifier)
    set_custom_user_getter(mock_user_getter)

    yield user_state
    set_custom_token_verifier(None)
    set_custom_user_getter(None)

@pytest.fixture
def make_admin_client(auth_mock, mock_db):
    def _create(uid: str = "admin_super", permissions: list = None):
        if permissions is None:
            permissions = [
                "schools.read",
                "schools.write",
                "invites.issue",
                "invites.revoke",
                "join_requests.read",
                "join_requests.decide",
                "audit.read",
            ]

        email = f"{uid}@thinkgrow.app"
        create_or_update_admin_user(
            uid=uid,
            email=email,
            active=True,
            permissions=permissions,
        )

        client = TestClient(app)
        token = f"token_{uid}"
        login_res = client.post(
            "/api/admin/session",
            json={"id_token": token},
            headers={"Origin": ALLOWED_ORIGIN},
        )
        assert login_res.status_code == 200, f"Login failed: {login_res.text}"

        csrf = login_res.json()["csrf_token"]
        cookie = login_res.cookies.get(settings.cookie_name)
        client.cookies.set(settings.cookie_name, cookie)
        client.headers.update({
            "Origin": ALLOWED_ORIGIN,
            "x-csrf-token": csrf,
        })
        client.admin_uid = uid
        client.csrf_token = csrf
        return client

    return _create

@pytest.fixture
def authed_client(make_admin_client):
    return make_admin_client("admin_super")
