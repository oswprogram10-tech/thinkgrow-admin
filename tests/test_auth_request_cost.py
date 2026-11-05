"""Per-request admin auth cost: cached live account check, throttled last-seen writes."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from api.auth import dependencies, firebase_auth
from api.repositories import admin_sessions


@pytest.fixture(autouse=True)
def _clean_cache():
    firebase_auth.clear_user_record_cache()
    yield
    firebase_auth.clear_user_record_cache()


def _fake_user(uid="admin-1", disabled=False, valid_after_ms=0):
    return SimpleNamespace(uid=uid, disabled=disabled, tokens_valid_after_timestamp=valid_after_ms)


def test_live_account_record_is_reused_within_cache_window(monkeypatch):
    calls = []
    clock = [1000.0]
    monkeypatch.setattr(firebase_auth, "_custom_user_getter", None)
    monkeypatch.setattr(firebase_auth, "ensure_firebase_initialized", lambda: None)
    monkeypatch.setattr(firebase_auth.auth, "get_user", lambda uid: calls.append(uid) or _fake_user(uid))
    monkeypatch.setattr(firebase_auth.time, "monotonic", lambda: clock[0])

    first = firebase_auth.get_firebase_user_record("admin-1")
    clock[0] += firebase_auth.USER_RECORD_CACHE_SECONDS - 1
    second = firebase_auth.get_firebase_user_record("admin-1")
    assert first == second == {"uid": "admin-1", "disabled": False, "tokens_valid_after_timestamp": 0}
    assert calls == ["admin-1"]

    clock[0] += 2
    firebase_auth.get_firebase_user_record("admin-1")
    assert calls == ["admin-1", "admin-1"], "an expired entry asks Firebase Auth again"


def test_cached_record_cannot_be_mutated_by_callers(monkeypatch):
    monkeypatch.setattr(firebase_auth, "_custom_user_getter", None)
    monkeypatch.setattr(firebase_auth, "ensure_firebase_initialized", lambda: None)
    monkeypatch.setattr(firebase_auth.auth, "get_user", lambda uid: _fake_user(uid))
    record = firebase_auth.get_firebase_user_record("admin-1")
    record["disabled"] = True
    assert firebase_auth.get_firebase_user_record("admin-1")["disabled"] is False


def test_missing_account_is_not_cached(monkeypatch):
    calls = []

    def missing(uid):
        calls.append(uid)
        raise firebase_auth.auth.UserNotFoundError("missing")

    monkeypatch.setattr(firebase_auth, "_custom_user_getter", None)
    monkeypatch.setattr(firebase_auth, "ensure_firebase_initialized", lambda: None)
    monkeypatch.setattr(firebase_auth.auth, "get_user", missing)
    assert firebase_auth.get_firebase_user_record("gone") is None
    assert firebase_auth.get_firebase_user_record("gone") is None
    assert calls == ["gone", "gone"]


def test_last_seen_is_stale_boundaries():
    now = datetime(2026, 11, 6, 3, 0, 0, tzinfo=timezone.utc)
    interval = admin_sessions.LAST_SEEN_WRITE_INTERVAL_SECONDS
    assert admin_sessions.last_seen_is_stale(None, now)
    assert admin_sessions.last_seen_is_stale("not-a-date", now)
    assert not admin_sessions.last_seen_is_stale((now - timedelta(seconds=interval - 1)).isoformat(), now)
    assert admin_sessions.last_seen_is_stale((now - timedelta(seconds=interval)).isoformat(), now)
    assert admin_sessions.last_seen_is_stale("2026-11-06T02:00:00Z", now)


def _request(method="GET"):
    return SimpleNamespace(
        cookies={"__session": "raw-session-token"},
        method=method,
        headers={},
        state=SimpleNamespace(),
    )


def _wire_dependency(monkeypatch, last_seen_at):
    writes = []
    session = {
        "uid": "admin-1",
        "purpose": "admin",
        "revoked": False,
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "auth_time": 1,
        "last_seen_at": last_seen_at,
    }
    monkeypatch.setattr(dependencies, "get_admin_session", lambda h: dict(session))
    monkeypatch.setattr(dependencies, "get_admin_user", lambda uid: {"active": True, "email": "a@example.test", "permissions": []})
    monkeypatch.setattr(dependencies, "get_firebase_user_record", lambda uid: {"uid": uid, "disabled": False, "tokens_valid_after_timestamp": 0})
    monkeypatch.setattr(dependencies, "update_last_seen", lambda h: writes.append(h))
    return writes


def test_recent_session_skips_last_seen_write(monkeypatch):
    writes = _wire_dependency(monkeypatch, datetime.now(timezone.utc).isoformat())
    profile = dependencies.get_current_admin(_request())
    assert profile.uid == "admin-1"
    assert writes == []


def test_stale_session_writes_last_seen(monkeypatch):
    writes = _wire_dependency(monkeypatch, (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat())
    dependencies.get_current_admin(_request())
    assert len(writes) == 1
