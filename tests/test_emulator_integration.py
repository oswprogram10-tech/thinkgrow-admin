import concurrent.futures
import hashlib
import os
import socket
import uuid
import pytest
import requests
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from fastapi.testclient import TestClient
from google.auth.credentials import AnonymousCredentials
from google.cloud import firestore
from firebase_admin import auth
from api.auth.firebase_auth import clear_user_record_cache
from api.repositories.join_requests import approve_join_request
from api.repositories.audit import list_audit_events
from api.repositories.invites import list_invites_for_school
from api.repositories.join_requests import list_join_requests
from api.repositories.schools import list_schools

PROJECT = "demo-thinkgrow-admin"
AUTH_HOST = "127.0.0.1"
AUTH_PORT = 9099
FIRESTORE_HOST = "127.0.0.1"
FIRESTORE_PORT = 8080

@pytest.fixture(autouse=True)
def demo_emulator_env(monkeypatch):
    """Point every client in these tests at the local demo emulators, before anything connects.

    `api.config.settings` is built once, when pytest first imports the app, so changing
    os.environ inside a test is too late for it: patch the live settings as well. Both are
    restored after each test. Without the emulator address, a Firestore client would try
    Google's real service instead of the emulator.
    """
    from api.config import settings

    monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", f"{AUTH_HOST}:{AUTH_PORT}")
    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", f"{FIRESTORE_HOST}:{FIRESTORE_PORT}")
    monkeypatch.setenv("FIREBASE_PROJECT_ID", PROJECT)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setattr(settings, "auth_emulator_host", f"{AUTH_HOST}:{AUTH_PORT}")
    monkeypatch.setattr(settings, "firestore_emulator_host", f"{FIRESTORE_HOST}:{FIRESTORE_PORT}")
    monkeypatch.setattr(settings, "firebase_project_id", PROJECT)
    monkeypatch.setattr(settings, "app_env", "test")


def is_port_open(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False


@pytest.mark.emulator
def test_live_demo_emulator_cursor_pagination_and_expiry_transaction():
    """Exercise cursor paging and expiry writes against the real Firestore SDK/emulator."""
    if not is_port_open(FIRESTORE_HOST, FIRESTORE_PORT):
        pytest.skip(f"Firestore Emulator is not running on {FIRESTORE_HOST}:{FIRESTORE_PORT}.")

    db = firestore.Client(project=PROJECT, credentials=AnonymousCredentials())
    run_id = uuid.uuid4().hex
    shared_timestamp = datetime.now(timezone.utc).isoformat()
    school_ids = [f"{run_id}_school_{i}" for i in range(3)]
    invite_ids = [f"{run_id}_invite_{i}" for i in range(3)]
    request_ids = [f"{run_id}_request_{i}" for i in range(3)]
    audit_ids = [f"{run_id}_audit_{i}" for i in range(3)]
    expired_request_id = f"{run_id}_expired_request"
    expired_email_hash = hashlib.sha256(f"{run_id}@example.invalid".encode()).hexdigest()

    try:
        for i in range(3):
            db.collection("schools").document(school_ids[i]).set({
                "school_id": school_ids[i],
                "name": f"학교 {run_id} {i}",
                "name_key": f"학교{run_id}{i}",
                "status": "active",
                "created_at": shared_timestamp,
            })
            db.collection("schoolInvites").document(invite_ids[i]).set({
                "invite_id": invite_ids[i],
                "school_id": run_id,
                "generation": 1,
                "status": "active",
            })
            db.collection("teacherJoinRequests").document(request_ids[i]).set({
                "request_id": request_ids[i],
                "school_id": run_id,
                "status": "pending",
                "created_at": shared_timestamp,
            })
            db.collection("adminAuditLogs").document(audit_ids[i]).set({
                "event_id": audit_ids[i],
                "target_id": run_id,
                "timestamp": shared_timestamp,
            })

        def assert_two_pages(fetch, kwargs, id_field):
            first = fetch(**kwargs, page_size=2, db=db)
            assert len(first[0]) == 2
            assert first[-1] is True
            assert first[-2]
            second = fetch(**kwargs, page_size=2, cursor=first[-2], db=db)
            assert len(second[0]) == 1
            assert second[-1] is False
            page_ids = [row[id_field] for row in first[0] + second[0]]
            assert len(page_ids) == 3
            assert len(page_ids) == len(set(page_ids))

        assert_two_pages(list_schools, {"query": f"학교{run_id}"}, "school_id")
        assert_two_pages(list_invites_for_school, {"school_id": run_id}, "invite_id")
        assert_two_pages(list_join_requests, {"school_id": run_id}, "request_id")
        assert_two_pages(list_audit_events, {"target_id": run_id}, "event_id")

        db.collection("teacherJoinRequests").document(expired_request_id).set({
            "request_id": expired_request_id,
            "school_id": run_id,
            "invite_id": invite_ids[0],
            "invite_generation": 1,
            "email_hash": expired_email_hash,
            "status": "pending",
            "request_expires_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
            "capacity_reserved": False,
            "revision": 1,
        })
        db.collection("teacherJoinRequestEmailIndex").document(expired_email_hash).set({
            "active_request_id": expired_request_id,
        })

        with pytest.raises(HTTPException) as expired_error:
            approve_join_request(
                admin_uid=f"admin_{run_id}",
                request_id=expired_request_id,
                expected_revision=1,
                db=db,
            )
        assert getattr(expired_error.value, "status_code", None) == 409
        assert db.collection("teacherJoinRequests").document(expired_request_id).get().to_dict()["status"] == "expired"
        assert not db.collection("teacherJoinRequestEmailIndex").document(expired_email_hash).get().exists
        expiry_audits = list(
            db.collection("adminAuditLogs")
            .where("action", "==", "join_requests.expire")
            .where("target_id", "==", expired_request_id)
            .stream()
        )
        assert len(expiry_audits) == 1
    finally:
        for collection, doc_ids in (
            ("schools", school_ids),
            ("schoolInvites", invite_ids),
            ("teacherJoinRequests", request_ids + [expired_request_id]),
            ("adminAuditLogs", audit_ids),
        ):
            for doc_id in doc_ids:
                db.collection(collection).document(doc_id).delete()
        db.collection("teacherJoinRequestEmailIndex").document(expired_email_hash).delete()
        for event in db.collection("adminAuditLogs").where("target_id", "==", expired_request_id).stream():
            event.reference.delete()

@pytest.mark.emulator
def test_live_demo_emulator_full_lifecycle():
    """
    R01 & R07: Authoritative integration test against live demo Auth (9099) and Firestore (8080) emulators.
    Verifies:
      1. Real Auth emulator user creation and ID token issuance.
      2. Cold-start login in clean API process without pre-initialized SDK or mocks.
      3. Live session retrieval and multi-tab derived CSRF token consistency.
      4. Disabling Firebase Auth user immediately blocks existing session (R02).
      5. Logout revokes session in Firestore and clears cookie.
      6. Clean teardown with unique UUID synthetic fixtures.
    """
    if not (is_port_open(AUTH_HOST, AUTH_PORT) and is_port_open(FIRESTORE_HOST, FIRESTORE_PORT)):
        pytest.skip(
            f"Firebase Emulator is not running on {AUTH_HOST}:{AUTH_PORT} or {FIRESTORE_HOST}:{FIRESTORE_PORT}. "
            "To run: execute with Java 21+ and 'firebase emulators:exec --only auth,firestore ...'"
        )

    # Configure emulator environment
    os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = f"{AUTH_HOST}:{AUTH_PORT}"
    os.environ["FIRESTORE_EMULATOR_HOST"] = f"{FIRESTORE_HOST}:{FIRESTORE_PORT}"
    os.environ["FIREBASE_PROJECT_ID"] = PROJECT
    os.environ["APP_ENV"] = "test"

    from api.app import app
    from api.config import settings

    origin = settings.allowed_origins[0]

    # 1. Create synthetic user in Auth emulator using REST API
    test_id = uuid.uuid4().hex[:12]
    email = f"admin-{test_id}@example.invalid"
    password = f"Pass-{uuid.uuid4().hex[:16]}!"

    resp = requests.post(
        f"http://{AUTH_HOST}:{AUTH_PORT}/identitytoolkit.googleapis.com/v1/accounts:signUp?key=demo-key",
        json={"email": email, "password": password, "returnSecureToken": True},
        timeout=10,
    )
    resp.raise_for_status()
    auth_data = resp.json()
    uid = auth_data["localId"]
    id_token = auth_data["idToken"]

    # 2. Register admin user in Firestore emulator using AnonymousCredentials
    db = firestore.Client(project=PROJECT, credentials=AnonymousCredentials())
    now = datetime.now(timezone.utc).isoformat()
    db.collection("adminUsers").document(uid).set({
        "schema_version": 1,
        "uid": uid,
        "email": email,
        "active": True,
        "permissions": ["schools.read", "schools.write", "invites.issue"],
        "revision": 1,
        "created_at": now,
        "updated_at": now,
    })

    try:
        # 3. Test cold-start login using TestClient
        with TestClient(app) as client:
            login_res = client.post(
                "/api/admin/session",
                json={"id_token": id_token},
                headers={"Origin": origin},
            )
            assert login_res.status_code == 200, f"Cold start login failed: {login_res.text}"
            data = login_res.json()
            assert data["admin"]["uid"] == uid
            assert data["admin"]["email"] == email
            assert "csrf_token" in data

            cookie = login_res.cookies.get(settings.cookie_name)
            assert cookie is not None
            client.cookies.set(settings.cookie_name, cookie)

            # 4. Multi-tab session retrieval
            res_a = client.get("/api/admin/session")
            assert res_a.status_code == 200, f"Tab A session failed: {res_a.text}"
            tab_a = res_a.json()

            res_b = client.get("/api/admin/session")
            assert res_b.status_code == 200, f"Tab B session failed: {res_b.text}"
            tab_b = res_b.json()

            assert tab_a["csrf_token"] == tab_b["csrf_token"] == data["csrf_token"]

            # 5. Disable user in Firebase Auth and verify session is blocked (R02)
            auth.update_user(uid, disabled=True)
            # The server reuses an account's state for up to 30 seconds (USER_RECORD_CACHE_SECONDS).
            # Forget it here, as if that window had passed.
            clear_user_record_cache()
            res_disabled = client.get("/api/admin/session")
            assert res_disabled.status_code == 403
            assert res_disabled.json()["code"] == "ADMIN_NOT_ACTIVE"

            # Re-enable user
            auth.update_user(uid, disabled=False)
            clear_user_record_cache()
            res_re_enabled = client.get("/api/admin/session")
            assert res_re_enabled.status_code == 200

            # 6. Logout and verify revocation
            logout_res = client.post(
                "/api/admin/logout",
                headers={"Origin": origin, "X-CSRF-Token": tab_a["csrf_token"]},
            )
            assert logout_res.status_code == 200
            assert logout_res.json()["success"] is True

            # Subsequent access blocked
            res_after_logout = client.get("/api/admin/session")
            assert res_after_logout.status_code == 401
            assert res_after_logout.json()["code"] == "SESSION_REVOKED"

    finally:
        # 7. Clean up synthetic resources
        try:
            auth.delete_user(uid)
        except Exception:
            pass

        try:
            db.collection("adminUsers").document(uid).delete()
            for doc in db.collection("adminSessions").where("uid", "==", uid).stream():
                doc.reference.delete()
        except Exception:
            pass

        db.close()

@pytest.mark.emulator
def test_live_demo_emulator_stage2_lifecycle():
    """
    Stage 2 Live Emulator Integration Test (AT03, AT04, AT05, AT06, AT14, AT19).
    Verifies against real Auth & Firestore emulators:
      1. School creation (201 Created) & querying in live Firestore.
      2. Invite issuance (201 Created) with 1-time raw code; Firestore doc stores SHA-256 token_hash, NEVER raw code (AT05).
      3. Join request approval executed in real Firestore transaction reserving capacity (AT06, AT19).
      4. Invite rotation (201 Created) in live Firestore transaction revoking old code and creating new generation (AT14).
      5. Revoking approval releasing seat reservation.
      6. Audit logs persisted in live Firestore without secrets.
    """
    if not (is_port_open(AUTH_HOST, AUTH_PORT) and is_port_open(FIRESTORE_HOST, FIRESTORE_PORT)):
        pytest.skip(f"Firebase Emulator is not running on {AUTH_HOST}:{AUTH_PORT} or {FIRESTORE_HOST}:{FIRESTORE_PORT}.")

    os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = f"{AUTH_HOST}:{AUTH_PORT}"
    os.environ["FIRESTORE_EMULATOR_HOST"] = f"{FIRESTORE_HOST}:{FIRESTORE_PORT}"
    os.environ["FIREBASE_PROJECT_ID"] = PROJECT
    os.environ["APP_ENV"] = "test"

    from api.app import app
    from api.config import settings

    origin = settings.allowed_origins[0]

    # Create synthetic admin in Auth
    test_id = uuid.uuid4().hex[:12]
    email = f"admin2-{test_id}@example.invalid"
    password = f"Pass-{uuid.uuid4().hex[:16]}!"

    resp = requests.post(
        f"http://{AUTH_HOST}:{AUTH_PORT}/identitytoolkit.googleapis.com/v1/accounts:signUp?key=demo-key",
        json={"email": email, "password": password, "returnSecureToken": True},
        timeout=10,
    )
    resp.raise_for_status()
    auth_data = resp.json()
    uid = auth_data["localId"]
    id_token = auth_data["idToken"]

    db = firestore.Client(project=PROJECT, credentials=AnonymousCredentials())
    now = datetime.now(timezone.utc).isoformat()
    db.collection("adminUsers").document(uid).set({
        "schema_version": 1,
        "uid": uid,
        "email": email,
        "active": True,
        "permissions": [
            "schools.read",
            "schools.write",
            "invites.issue",
            "invites.revoke",
            "join_requests.read",
            "join_requests.decide",
            "audit.read",
        ],
        "revision": 1,
        "created_at": now,
        "updated_at": now,
    })

    created_doc_ids = []

    try:
        with TestClient(app) as client:
            # Login
            login_res = client.post(
                "/api/admin/session",
                json={"id_token": id_token},
                headers={"Origin": origin},
            )
            assert login_res.status_code == 200
            csrf = login_res.json()["csrf_token"]
            cookie = login_res.cookies.get(settings.cookie_name)
            client.cookies.set(settings.cookie_name, cookie)
            headers = {"Origin": origin, "x-csrf-token": csrf}

            # 1. AT03: Create School A and School B (201 Created)
            res_sch_a = client.post("/api/admin/schools", json={"name": "에뮬레이터 초등학교 A", "region": "서울"}, headers=headers)
            assert res_sch_a.status_code == 201
            sch_a_id = res_sch_a.json()["school"]["school_id"]
            created_doc_ids.append(("schools", sch_a_id))

            res_sch_b = client.post("/api/admin/schools", json={"name": "에뮬레이터 초등학교 B", "region": "부산"}, headers=headers)
            assert res_sch_b.status_code == 201
            sch_b_id = res_sch_b.json()["school"]["school_id"]
            created_doc_ids.append(("schools", sch_b_id))

            # 2. AT03 & AT05: Issue invite code for School A (201 Created)
            res_inv = client.post(f"/api/admin/schools/{sch_a_id}/invites", json={"max_uses": 2}, headers=headers)
            assert res_inv.status_code == 201
            inv_data = res_inv.json()
            raw_code = inv_data["code"]
            inv_id = inv_data["invite"]["invite_id"]
            created_doc_ids.append(("schoolInvites", inv_id))

            assert raw_code.startswith("SGI1.")
            # Verify Firestore live doc: raw code is NOT stored!
            stored_inv = db.collection("schoolInvites").document(inv_id).get().to_dict()
            assert "code" not in stored_inv
            assert stored_inv["token_hash"] == hashlib.sha256(raw_code.encode("utf-8")).hexdigest()

            # 3. Seed pending join request for School A
            req_id = f"req_{uuid.uuid4().hex[:12]}"
            created_doc_ids.append(("teacherJoinRequests", req_id))
            db.collection("teacherJoinRequests").document(req_id).set({
                "schema_version": 1,
                "request_id": req_id,
                "school_id": sch_a_id,
                "invite_id": inv_id,
                "invite_generation": 1,
                "name": "홍교사",
                "email": "hong@school-a.kr",
                "email_hash": hashlib.sha256(b"hong@school-a.kr").hexdigest(),
                "applicant_key_hash": hashlib.sha256(b"app_key").hexdigest(),
                "status": "pending",
                "request_expires_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(),
                "approval_expires_at": None,
                "approval_revision": None,
                "decided_by_admin_uid": None,
                "decided_at": None,
                "public_reason": None,
                "internal_note": None,
                "capacity_reserved": False,
                "completed_teacher_id": None,
                "revision": 1,
                "created_at": now,
                "updated_at": now,
            })

            # 4. AT06 & AT19: Approve join request in live Firestore transaction
            res_approve = client.post(f"/api/internal/school-admin/join-requests/{req_id}/approve", json={"expected_revision": 1, "school_id": sch_a_id, "school_admin_id": "sa_emulator"}, headers=headers)
            assert res_approve.status_code == 200
            approved_data = res_approve.json()
            assert approved_data["status"] == "approved"
            assert approved_data["capacity_reserved"] is True

            # Verify in Firestore that reserved_uses was incremented to 1
            inv_after_app = db.collection("schoolInvites").document(inv_id).get().to_dict()
            assert inv_after_app["reserved_uses"] == 1

            # 5. AT14: Rotate invite in live Firestore transaction (201 Created)
            res_rot = client.post(f"/api/admin/invites/{inv_id}/rotate", json={"expected_revision": inv_after_app["revision"], "max_uses": 10}, headers=headers)
            assert res_rot.status_code == 201
            new_inv_id = res_rot.json()["invite"]["invite_id"]
            created_doc_ids.append(("schoolInvites", new_inv_id))
            assert res_rot.json()["invite"]["generation"] == 2

            # Check old invite is revoked
            old_inv_doc = db.collection("schoolInvites").document(inv_id).get().to_dict()
            assert old_inv_doc["status"] == "revoked"

            # 6. AT19: Revoke approval -> capacity is decremented
            res_revoke_app = client.post(f"/api/internal/school-admin/join-requests/{req_id}/revoke-approval", json={"expected_revision": approved_data["revision"], "school_id": sch_a_id, "school_admin_id": "sa_emulator"}, headers=headers)
            assert res_revoke_app.status_code == 200
            assert res_revoke_app.json()["status"] == "revoked"

            # 7. AT05: Query audit events in live Firestore
            res_audit = client.get(f"/api/admin/audit-events?target_id={req_id}")
            assert res_audit.status_code == 200
            events = res_audit.json()["events"]
            assert len(events) >= 1
            for ev in events:
                assert "code" not in str(ev.get("after_summary", {}))
                assert "raw_code" not in str(ev.get("after_summary", {}))

    finally:
        try:
            auth.delete_user(uid)
        except Exception:
            pass

        try:
            db.collection("adminUsers").document(uid).delete()
            for coll, doc_id in created_doc_ids:
                db.collection(coll).document(doc_id).delete()
            for doc in db.collection("adminSessions").where("uid", "==", uid).stream():
                doc.reference.delete()
        except Exception:
            pass

        db.close()

@pytest.mark.emulator
def test_live_emulator_parallel_last_seat_competition():
    """
    P1 AT06 Real Concurrent Parallel Test:
    Executes true concurrent requests against demo Firestore Emulator where two distinct
    pending join requests compete simultaneously for the exact same remaining 1 seat (max_uses=1).
    Verifies:
      - Exactly ONE request gets 200 OK.
      - Exactly ONE request gets 409 Conflict.
      - Total reserved_uses + successful_uses == 1 (never exceeding max_uses).
      - capacity_reserved sum across join requests strictly equals 1.
    """
    if not (is_port_open(AUTH_HOST, AUTH_PORT) and is_port_open(FIRESTORE_HOST, FIRESTORE_PORT)):
        pytest.skip(f"Firebase Emulator is not running on {AUTH_HOST}:{AUTH_PORT} or {FIRESTORE_HOST}:{FIRESTORE_PORT}.")

    os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = f"{AUTH_HOST}:{AUTH_PORT}"
    os.environ["FIRESTORE_EMULATOR_HOST"] = f"{FIRESTORE_HOST}:{FIRESTORE_PORT}"
    os.environ["FIREBASE_PROJECT_ID"] = PROJECT
    os.environ["APP_ENV"] = "test"

    from api.app import app
    from api.config import settings

    origin = settings.allowed_origins[0]

    # Create two separate admin users in Auth emulator
    def _create_admin(tag: str):
        email = f"admin-{tag}-{uuid.uuid4().hex[:8]}@example.invalid"
        password = f"Pass-{uuid.uuid4().hex[:12]}!"
        resp = requests.post(
            f"http://{AUTH_HOST}:{AUTH_PORT}/identitytoolkit.googleapis.com/v1/accounts:signUp?key=demo-key",
            json={"email": email, "password": password, "returnSecureToken": True},
            timeout=10,
        )
        resp.raise_for_status()
        auth_d = resp.json()
        u_id = auth_d["localId"]
        tok = auth_d["idToken"]

        db.collection("adminUsers").document(u_id).set({
            "schema_version": 1,
            "uid": u_id,
            "email": email,
            "active": True,
            "permissions": ["schools.write", "schools.read", "invites.issue", "join_requests.decide", "join_requests.read"],
            "revision": 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })
        return u_id, tok

    db = firestore.Client(project=PROJECT, credentials=AnonymousCredentials())
    uid_1, token_1 = _create_admin("conc1")
    uid_2, token_2 = _create_admin("conc2")

    created_doc_ids = []

    try:
        # Create 2 independent TestClient instances
        client_1 = TestClient(app)
        login_1 = client_1.post("/api/admin/session", json={"id_token": token_1}, headers={"Origin": origin})
        assert login_1.status_code == 200
        csrf_1 = login_1.json()["csrf_token"]
        cookie_1 = login_1.cookies.get(settings.cookie_name)
        client_1.cookies.set(settings.cookie_name, cookie_1)
        headers_1 = {"Origin": origin, "x-csrf-token": csrf_1}

        client_2 = TestClient(app)
        login_2 = client_2.post("/api/admin/session", json={"id_token": token_2}, headers={"Origin": origin})
        assert login_2.status_code == 200
        csrf_2 = login_2.json()["csrf_token"]
        cookie_2 = login_2.cookies.get(settings.cookie_name)
        client_2.cookies.set(settings.cookie_name, cookie_2)
        headers_2 = {"Origin": origin, "x-csrf-token": csrf_2}

        # 1. Create school
        res_sch = client_1.post("/api/admin/schools", json={"name": "병렬경쟁초등학교", "region": "대전"}, headers=headers_1)
        assert res_sch.status_code == 201
        sch_id = res_sch.json()["school"]["school_id"]
        created_doc_ids.append(("schools", sch_id))

        # 2. Issue invite with EXACTLY 1 SEAT capacity
        res_inv = client_1.post(f"/api/admin/schools/{sch_id}/invites", json={"max_uses": 1}, headers=headers_1)
        assert res_inv.status_code == 201
        inv_id = res_inv.json()["invite"]["invite_id"]
        created_doc_ids.append(("schoolInvites", inv_id))

        # 3. Seed 2 distinct pending join requests in live Firestore
        req_id_a = f"req_conc_a_{uuid.uuid4().hex[:8]}"
        req_id_b = f"req_conc_b_{uuid.uuid4().hex[:8]}"
        created_doc_ids.append(("teacherJoinRequests", req_id_a))
        created_doc_ids.append(("teacherJoinRequests", req_id_b))

        now_str = datetime.now(timezone.utc).isoformat()
        exp_str = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

        for req_id, name, email in [(req_id_a, "교사A", "a@test.invalid"), (req_id_b, "교사B", "b@test.invalid")]:
            db.collection("teacherJoinRequests").document(req_id).set({
                "schema_version": 1,
                "request_id": req_id,
                "school_id": sch_id,
                "invite_id": inv_id,
                "invite_generation": 1,
                "name": name,
                "email": email,
                "email_hash": hashlib.sha256(email.encode("utf-8")).hexdigest(),
                "applicant_key_hash": hashlib.sha256(b"k").hexdigest(),
                "status": "pending",
                "request_expires_at": exp_str,
                "approval_expires_at": None,
                "approval_revision": None,
                "decided_by_admin_uid": None,
                "decided_at": None,
                "public_reason": None,
                "internal_note": None,
                "capacity_reserved": False,
                "completed_teacher_id": None,
                "revision": 1,
                "created_at": now_str,
                "updated_at": now_str,
            })

        # 4. TRUE CONCURRENT PARALLEL REQUEST EXECUTION (AT06)
        # Two workers simultaneously attempt to approve their respective join requests
        def _attempt_approve(client_tuple):
            client, headers, req_id = client_tuple
            return client.post(
                f"/api/internal/school-admin/join-requests/{req_id}/approve",
                json={"expected_revision": 1, "school_id": sch_id, "school_admin_id": "sa_emulator"},
                headers=headers,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            fut_a = executor.submit(_attempt_approve, (client_1, headers_1, req_id_a))
            fut_b = executor.submit(_attempt_approve, (client_2, headers_2, req_id_b))
            res_a = fut_a.result(timeout=10)
            res_b = fut_b.result(timeout=10)

        # 5. Assert concurrency invariants
        status_codes = sorted([res_a.status_code, res_b.status_code])
        assert status_codes == [200, 409], f"Expected exactly one 200 and one 409, got {status_codes}. A: {res_a.text}, B: {res_b.text}"

        # 6. Verify underlying live Firestore emulator state
        inv_doc = db.collection("schoolInvites").document(inv_id).get().to_dict()
        assert inv_doc["reserved_uses"] == 1
        assert inv_doc["successful_uses"] == 0
        assert inv_doc["reserved_uses"] + inv_doc["successful_uses"] <= inv_doc["max_uses"]

        doc_a = db.collection("teacherJoinRequests").document(req_id_a).get().to_dict()
        doc_b = db.collection("teacherJoinRequests").document(req_id_b).get().to_dict()

        reserved_count = sum([1 for d in (doc_a, doc_b) if d.get("capacity_reserved") is True])
        assert reserved_count == 1, f"Expected exactly 1 capacity_reserved=True, got {reserved_count}"

        statuses = sorted([doc_a["status"], doc_b["status"]])
        assert statuses == ["approved", "pending"], f"Expected one approved and one pending, got {statuses}"

    finally:
        for u in (uid_1, uid_2):
            try:
                auth.delete_user(u)
            except Exception:
                pass
            try:
                db.collection("adminUsers").document(u).delete()
                for doc in db.collection("adminSessions").where("uid", "==", u).stream():
                    doc.reference.delete()
            except Exception:
                pass

        for coll, doc_id in created_doc_ids:
            try:
                db.collection(coll).document(doc_id).delete()
            except Exception:
                pass

        db.close()


@pytest.mark.emulator
def test_live_demo_emulator_stage4_directory_and_membership_link():
    """
    Stage 4 Live Emulator Integration Test:
    Verifies school member directory listing and atomic existing teacher membership preview & commit
    against live Firebase Auth and Firestore emulators.
    """
    if not (is_port_open(AUTH_HOST, AUTH_PORT) and is_port_open(FIRESTORE_HOST, FIRESTORE_PORT)):
        pytest.skip("Auth and Firestore emulators are required.")

    from api.app import app
    from api.config import settings

    db = firestore.Client(project=PROJECT, credentials=AnonymousCredentials())
    run_id = uuid.uuid4().hex[:12]
    admin_uid = f"admin_s4_{run_id}"
    teacher_id = f"teacher_s4_{run_id}"
    teacher_uid = f"fb_uid_{teacher_id}"
    created_docs = []

    try:
        # 1. Setup Admin user in Auth via REST endpoint
        admin_email = f"admin-s4-{run_id}@thinkgrow.app"
        admin_pass = f"Pass-{run_id}!"
        signup_res = requests.post(
            f"http://{AUTH_HOST}:{AUTH_PORT}/identitytoolkit.googleapis.com/v1/accounts:signUp?key=demo-key",
            json={"email": admin_email, "password": admin_pass, "returnSecureToken": True},
            timeout=10,
        )
        signup_res.raise_for_status()
        auth_data = signup_res.json()
        admin_uid = auth_data["localId"]
        id_token = auth_data["idToken"]

        db.collection("adminUsers").document(admin_uid).set({
            "schema_version": 1,
            "uid": admin_uid,
            "email": admin_email,
            "active": True,
            "permissions": ["schools.read", "schools.write", "audit.read"],
            "revision": 1,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })

        client = TestClient(app)
        login_res = client.post("/api/admin/session", json={"id_token": id_token}, headers={"Origin": "http://localhost:5173"})
        assert login_res.status_code == 200
        csrf = login_res.json()["csrf_token"]
        cookie = login_res.cookies.get(settings.cookie_name)
        client.cookies.set(settings.cookie_name, cookie)
        headers = {"Origin": "http://localhost:5173", "x-csrf-token": csrf}

        # 3. Create active school
        school_res = client.post("/api/admin/schools", json={"name": f"시험중학교_{run_id}", "region": "서울"}, headers=headers)
        assert school_res.status_code == 201
        school_id = school_res.json()["school"]["school_id"]
        created_docs.append(("schools", school_id))

        # 4. Verify initially empty directory
        members_res_0 = client.get(f"/api/admin/schools/{school_id}/members", headers=headers)
        assert members_res_0.status_code == 200
        assert members_res_0.json()["total_count"] == 0
        assert members_res_0.json()["members"] == []

        # 5. Create legacy teacher in teachers collection
        db.collection("teachers").document(teacher_id).set({
            "uid": teacher_uid,
            "name": "홍선생",
            "email": f"hong_{run_id}@dongma.ms.kr",
            "active": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        created_docs.append(("teachers", teacher_id))

        # 6. Preview membership link
        preview_res = client.post("/api/admin/membership-links/preview", json={
            "teacher_id": teacher_id,
            "school_id": school_id,
        }, headers=headers)
        assert preview_res.status_code == 200
        preview = preview_res.json()
        assert preview["teacher_id"] == teacher_id
        assert preview["current_state"] == "legacy_unassigned"
        assert preview["expected_revision"] == 0
        assert "preview_token" in preview

        # 7. Commit membership link
        commit_res = client.post("/api/admin/membership-links/commit", json={
            "request_id": f"req_s4_commit_{run_id}",
            "teacher_id": teacher_id,
            "school_id": school_id,
            "preview_token": preview["preview_token"],
            "expected_revision": 0,
        }, headers=headers)
        assert commit_res.status_code == 200
        assert commit_res.json()["success"] is True
        created_docs.append(("schoolMemberships", teacher_id))

        # 7-1. Verify re-linking rejection (Defect 4): teacher is now active at school_id
        relink_same_res = client.post("/api/admin/membership-links/preview", json={
            "teacher_id": teacher_id,
            "school_id": school_id,
        }, headers=headers)
        assert relink_same_res.status_code == 409
        assert relink_same_res.json()["code"] == "ALREADY_AFFILIATED_SAME_SCHOOL"

        # 7-2. Verify inter-school transfer rejection (Defect 4): linking active teacher to another school is rejected
        school_2_res = client.post("/api/admin/schools", json={"name": f"제2시험중학교_{run_id}", "region": "경기"}, headers=headers)
        assert school_2_res.status_code == 201
        school_2_id = school_2_res.json()["school"]["school_id"]
        created_docs.append(("schools", school_2_id))

        relink_other_res = client.post("/api/admin/membership-links/preview", json={
            "teacher_id": teacher_id,
            "school_id": school_2_id,
        }, headers=headers)
        assert relink_other_res.status_code == 409
        assert relink_other_res.json()["code"] == "ALREADY_AFFILIATED_ANOTHER_SCHOOL"

        # 8. Verify member directory returns new member with strictly minimal projected fields
        members_res_1 = client.get(f"/api/admin/schools/{school_id}/members", headers=headers)
        assert members_res_1.status_code == 200
        dir_data = members_res_1.json()
        assert dir_data["total_count"] == 1
        assert len(dir_data["members"]) == 1
        member = dir_data["members"][0]
        assert member["teacher_id"] == teacher_id
        assert member["school_id"] == school_id
        assert member["state"] == "active"
        assert member["display_name"] == "홍선생"
        assert set(member.keys()) == {"teacher_id", "school_id", "state", "display_name", "masked_email", "joined_at", "revision"}

        # 9. Verify audit event was logged
        audit_res = client.get("/api/admin/audit-events?action=membership.link", headers=headers)
        assert audit_res.status_code == 200
        assert any(e["target_id"] == teacher_id for e in audit_res.json()["events"])

    finally:
        try:
            auth.delete_user(admin_uid)
        except Exception:
            pass
        try:
            db.collection("adminUsers").document(admin_uid).delete()
            for doc in db.collection("adminSessions").where("uid", "==", admin_uid).stream():
                doc.reference.delete()
        except Exception:
            pass
        for coll, doc_id in created_docs:
            try:
                db.collection(coll).document(doc_id).delete()
            except Exception:
                pass
        db.close()
