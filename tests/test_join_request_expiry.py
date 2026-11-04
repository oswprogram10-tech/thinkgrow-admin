"""Lazy expiry of join requests that still hold invite capacity."""
import hashlib
from datetime import datetime, timedelta, timezone

from api.repositories.join_requests import (
    approve_join_request,
    expire_stale_requests_for_invite,
)
from api.repositories.teacher_applications import create_teacher_application

NOW = datetime(2026, 11, 4, 12, 0, tzinfo=timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _email_hash(email: str) -> str:
    return hashlib.sha256(email.strip().casefold().encode("utf-8")).hexdigest()


def _seed_school(db, school_id: str = "school-1") -> None:
    db.collection("schools").document(school_id).set({
        "schema_version": 1,
        "school_id": school_id,
        "name": "만료 정리 학교",
        "region": "서울",
        "status": "active",
        "revision": 1,
    })


def _seed_invite(
    db,
    invite_id: str = "invite-1",
    school_id: str = "school-1",
    max_uses: int = 5,
    reserved_uses: int = 0,
    successful_uses: int = 0,
    revision: int = 1,
    generation: int = 1,
    expires_at: datetime = None,
) -> None:
    db.collection("schoolInvites").document(invite_id).set({
        "schema_version": 1,
        "invite_id": invite_id,
        "school_id": school_id,
        "generation": generation,
        "status": "active",
        "max_uses": max_uses,
        "reserved_uses": reserved_uses,
        "successful_uses": successful_uses,
        "revision": revision,
        "expires_at": _iso(expires_at or (NOW + timedelta(days=7))),
        "updated_at": _iso(NOW - timedelta(days=1)),
    })


def _seed_request(
    db,
    request_id: str,
    status: str,
    approval_expires_at: datetime = None,
    request_expires_at: datetime = None,
    email: str = "teacher@school.kr",
    revision: int = 2,
    capacity_reserved: bool = False,
    invite_id: str = "invite-1",
    school_id: str = "school-1",
    generation: int = 1,
) -> dict:
    email_hash = _email_hash(email)
    doc = {
        "schema_version": 1,
        "request_id": request_id,
        "school_id": school_id,
        "invite_id": invite_id,
        "invite_generation": generation,
        "name": "교사",
        "email": email,
        "email_hash": email_hash,
        "applicant_key_hash": hashlib.sha256(b"secret").hexdigest(),
        "status": status,
        "request_expires_at": _iso(request_expires_at or (NOW + timedelta(days=7))),
        "approval_expires_at": _iso(approval_expires_at) if approval_expires_at else None,
        "approval_revision": revision if status in {"approved", "completing", "completed"} else None,
        "decided_by_admin_uid": None,
        "decided_at": None,
        "public_reason": None,
        "internal_note": None,
        "capacity_reserved": capacity_reserved,
        "completed_teacher_id": None,
        "completed_uid": None,
        "revision": revision,
        "created_at": _iso(NOW - timedelta(days=8)),
        "updated_at": _iso(NOW - timedelta(days=1)),
    }
    db.collection("teacherJoinRequests").document(request_id).set(doc)
    db.collection("teacherJoinRequestEmailIndex").document(email_hash).set({
        "schema_version": 1,
        "email_hash": email_hash,
        "active_request_id": request_id,
        "school_id": school_id,
        "status": status,
        "updated_at": _iso(NOW - timedelta(days=1)),
    })
    return doc


def _seed_signup_job(db, request: dict, processing_until: datetime) -> str:
    request_id = request["request_id"]
    revision = request.get("approval_revision") or request.get("revision") or 0
    job_id = "signup_" + hashlib.sha256(f"{request_id}:{revision}".encode("utf-8")).hexdigest()[:40]
    db.collection("schoolSignupRequests").document(job_id).set({
        "schema_version": 1,
        "signup_request_id": job_id,
        "join_request_id": request_id,
        "status": "processing",
        "processing_until": _iso(processing_until),
        "updated_at": _iso(NOW - timedelta(minutes=5)),
    })
    return job_id


def _audit_events(db):
    return [snapshot.to_dict() for snapshot in db.collection("adminAuditLogs").stream()]


def test_expired_approval_releases_reserved_seat(mock_db):
    _seed_invite(mock_db, reserved_uses=1, revision=3)
    _seed_request(
        mock_db,
        "req_approved",
        "approved",
        approval_expires_at=NOW - timedelta(hours=1),
        email="approved@school.kr",
        revision=2,
        capacity_reserved=True,
    )

    assert expire_stale_requests_for_invite("invite-1", db=mock_db, now=NOW) == 1

    request = mock_db.collection("teacherJoinRequests").document("req_approved").get().to_dict()
    assert request["status"] == "expired"
    assert request["capacity_reserved"] is False
    assert request["revision"] == 3
    assert request["public_reason"] == "승인 유효기간이 지났습니다."

    invite = mock_db.collection("schoolInvites").document("invite-1").get().to_dict()
    assert invite["reserved_uses"] == 0
    assert invite["revision"] == 4

    assert not mock_db.collection("teacherJoinRequestEmailIndex").document(
        _email_hash("approved@school.kr")
    ).get().exists

    events = _audit_events(mock_db)
    assert len(events) == 1
    assert events[0]["admin_uid"] == "system:join-request-expiry"
    assert events[0]["action"] == "join_requests.expire"
    assert events[0]["target_id"] == "req_approved"
    assert events[0]["before_summary"]["status"] == "approved"
    assert events[0]["after_summary"]["status"] == "expired"


def test_expiry_keeps_newer_email_index(mock_db):
    _seed_invite(mock_db, reserved_uses=1, revision=3)
    _seed_request(
        mock_db,
        "req_expired",
        "approved",
        approval_expires_at=NOW - timedelta(hours=1),
        email="shared@school.kr",
        revision=2,
        capacity_reserved=True,
    )
    _seed_request(
        mock_db,
        "req_newer",
        "pending",
        email="shared@school.kr",
        revision=1,
    )

    index_before = mock_db.collection("teacherJoinRequestEmailIndex").document(
        _email_hash("shared@school.kr")
    ).get().to_dict()
    assert index_before["active_request_id"] == "req_newer"

    assert expire_stale_requests_for_invite("invite-1", db=mock_db, now=NOW) == 1

    expired = mock_db.collection("teacherJoinRequests").document("req_expired").get().to_dict()
    assert expired["status"] == "expired"
    index_after = mock_db.collection("teacherJoinRequestEmailIndex").document(
        _email_hash("shared@school.kr")
    ).get()
    assert index_after.exists
    assert index_after.to_dict()["active_request_id"] == "req_newer"


def test_expired_pending_does_not_touch_capacity(mock_db):
    _seed_invite(mock_db, reserved_uses=0, revision=5)
    _seed_request(
        mock_db,
        "req_pending",
        "pending",
        request_expires_at=NOW - timedelta(minutes=1),
        revision=1,
    )

    assert expire_stale_requests_for_invite("invite-1", db=mock_db, now=NOW) == 1

    request = mock_db.collection("teacherJoinRequests").document("req_pending").get().to_dict()
    assert request["status"] == "expired"
    assert request["public_reason"] == "신청 유효기간이 지났습니다."

    invite = mock_db.collection("schoolInvites").document("invite-1").get().to_dict()
    assert invite["reserved_uses"] == 0
    assert invite["revision"] == 5


def test_completing_with_active_lease_is_kept(mock_db):
    _seed_invite(mock_db, reserved_uses=1, revision=2)
    request = _seed_request(
        mock_db,
        "req_completing",
        "completing",
        approval_expires_at=NOW - timedelta(minutes=5),
        revision=3,
        capacity_reserved=True,
    )
    _seed_signup_job(mock_db, request, processing_until=NOW + timedelta(minutes=5))

    assert expire_stale_requests_for_invite("invite-1", db=mock_db, now=NOW) == 0

    kept = mock_db.collection("teacherJoinRequests").document("req_completing").get().to_dict()
    assert kept["status"] == "completing"
    assert kept["capacity_reserved"] is True
    invite = mock_db.collection("schoolInvites").document("invite-1").get().to_dict()
    assert invite["reserved_uses"] == 1
    assert _audit_events(mock_db) == []


def test_completing_with_expired_lease_is_expired(mock_db):
    _seed_invite(mock_db, reserved_uses=1, revision=2)
    request = _seed_request(
        mock_db,
        "req_completing",
        "completing",
        approval_expires_at=NOW - timedelta(minutes=5),
        revision=3,
        capacity_reserved=True,
    )
    _seed_signup_job(mock_db, request, processing_until=NOW - timedelta(minutes=1))

    assert expire_stale_requests_for_invite("invite-1", db=mock_db, now=NOW) == 1

    expired = mock_db.collection("teacherJoinRequests").document("req_completing").get().to_dict()
    assert expired["status"] == "expired"
    assert expired["public_reason"] == "승인 유효기간이 지났습니다."
    invite = mock_db.collection("schoolInvites").document("invite-1").get().to_dict()
    assert invite["reserved_uses"] == 0
    assert len(_audit_events(mock_db)) == 1


def test_unexpired_requests_untouched(mock_db):
    _seed_invite(mock_db, reserved_uses=1, revision=2)
    _seed_request(mock_db, "req_pending", "pending", request_expires_at=NOW + timedelta(hours=1), revision=1)
    _seed_request(
        mock_db,
        "req_approved",
        "approved",
        approval_expires_at=NOW + timedelta(hours=1),
        revision=2,
        capacity_reserved=True,
    )
    completing = _seed_request(
        mock_db,
        "req_completing",
        "completing",
        approval_expires_at=NOW + timedelta(hours=1),
        revision=3,
        capacity_reserved=True,
    )
    _seed_signup_job(mock_db, completing, processing_until=NOW + timedelta(minutes=10))

    assert expire_stale_requests_for_invite("invite-1", db=mock_db, now=NOW) == 0

    for request_id, status in (
        ("req_pending", "pending"),
        ("req_approved", "approved"),
        ("req_completing", "completing"),
    ):
        request = mock_db.collection("teacherJoinRequests").document(request_id).get().to_dict()
        assert request["status"] == status
    invite = mock_db.collection("schoolInvites").document("invite-1").get().to_dict()
    assert invite["reserved_uses"] == 1
    assert invite["revision"] == 2
    assert _audit_events(mock_db) == []


def test_approve_frees_capacity_from_expired_approval(mock_db):
    real_now = datetime.now(timezone.utc)
    _seed_school(mock_db)
    _seed_invite(
        mock_db,
        max_uses=1,
        reserved_uses=1,
        revision=1,
        expires_at=real_now + timedelta(days=1),
    )
    _seed_request(
        mock_db,
        "req_expired",
        "approved",
        approval_expires_at=real_now - timedelta(hours=1),
        email="expired@school.kr",
        revision=2,
        capacity_reserved=True,
        request_expires_at=real_now + timedelta(days=1),
    )
    _seed_request(
        mock_db,
        "req_waiting",
        "pending",
        request_expires_at=real_now + timedelta(hours=1),
        email="waiting@school.kr",
        revision=1,
    )

    approved = approve_join_request("admin_super", "req_waiting", 1, db=mock_db)

    assert approved["status"] == "approved"
    expired = mock_db.collection("teacherJoinRequests").document("req_expired").get().to_dict()
    assert expired["status"] == "expired"
    invite = mock_db.collection("schoolInvites").document("invite-1").get().to_dict()
    assert invite["reserved_uses"] == 1
    assert invite["successful_uses"] == 0


def test_create_application_after_expired_approval_succeeds(mock_db):
    real_now = datetime.now(timezone.utc)
    _seed_school(mock_db)
    _seed_invite(
        mock_db,
        max_uses=1,
        reserved_uses=1,
        revision=1,
        expires_at=real_now + timedelta(days=1),
    )
    token = "invite-token"
    code = f"SGI1.invite-1.{token}"
    invite = mock_db.collection("schoolInvites").document("invite-1").get().to_dict()
    invite.update({
        "token_hash": hashlib.sha256(code.encode("utf-8")).hexdigest(),
        "hash_version": "sha256-v1",
    })
    mock_db.collection("schoolInvites").document("invite-1").set(invite)
    _seed_request(
        mock_db,
        "req_expired",
        "approved",
        approval_expires_at=real_now - timedelta(hours=1),
        email="expired@school.kr",
        revision=2,
        capacity_reserved=True,
        request_expires_at=real_now + timedelta(days=1),
    )

    created = create_teacher_application(code, "새교사", "new@school.kr", db=mock_db)

    assert created["request_id"].startswith("req_")
    new_request = mock_db.collection("teacherJoinRequests").document(created["request_id"]).get().to_dict()
    assert new_request["status"] == "pending"
    expired = mock_db.collection("teacherJoinRequests").document("req_expired").get().to_dict()
    assert expired["status"] == "expired"
    invite = mock_db.collection("schoolInvites").document("invite-1").get().to_dict()
    assert invite["reserved_uses"] == 0
