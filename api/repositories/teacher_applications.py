"""Capability-protected teacher school applications and approved registration."""
import hashlib
import hmac
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException

from api.firebase_init import get_firestore_client
from api.repositories.audit import record_audit_event
from api.repositories.firestore import run_in_transaction
from api.repositories.join_requests import expire_stale_requests_for_invite

INVITES = "schoolInvites"
SCHOOLS = "schools"
REQUESTS = "teacherJoinRequests"
EMAIL_INDEX = "teacherJoinRequestEmailIndex"
MEMBERSHIPS = "schoolMemberships"
REQUEST_TTL = timedelta(days=7)
COMPLETION_LEASE = timedelta(minutes=10)
SIGNUP_JOBS = "schoolSignupRequests"

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _parse(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except ValueError:
        return None


def _email_hash(email: str) -> str:
    return hashlib.sha256(email.strip().casefold().encode("utf-8")).hexdigest()


def _applicant_hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _signup_job_id(request: Dict[str, Any]) -> str:
    revision = request.get("approval_revision") or request.get("revision") or 0
    source = f"{request.get('request_id', '')}:{revision}"
    return "signup_" + hashlib.sha256(source.encode("utf-8")).hexdigest()[:40]


def _parse_invite_code(code: str) -> tuple[str, str]:
    parts = code.split(".") if isinstance(code, str) else []
    if len(parts) != 3 or parts[0] != "SGI1" or not parts[1] or not parts[2]:
        raise HTTPException(status_code=400, detail="학교 초대 코드를 확인해 주세요.")
    return parts[1], hashlib.sha256(code.encode("utf-8")).hexdigest()


def _valid_invite(invite: Dict[str, Any], expected_hash: str, now: datetime) -> bool:
    expires = _parse(invite.get("expires_at"))
    return (hmac.compare_digest(str(invite.get("token_hash", "")), expected_hash)
            and invite.get("hash_version") == "sha256-v1"
            and invite.get("status") == "active"
            and expires is not None and expires > now
            and int(invite.get("successful_uses", 0)) + int(invite.get("reserved_uses", 0))
            < int(invite.get("max_uses", 0)))


def preview_teacher_invite(invite_code: str, db=None) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()
    invite_id, token_hash = _parse_invite_code(invite_code)
    snapshot = db.collection(INVITES).document(invite_id).get()
    invite = snapshot.to_dict() if snapshot.exists else None
    now = _now()
    if not invite or not _valid_invite(invite, token_hash, now):
        raise HTTPException(status_code=409, detail="학교 초대 코드가 만료되었거나 사용할 수 없습니다.")
    school_snapshot = db.collection(SCHOOLS).document(invite.get("school_id", "")).get()
    school = school_snapshot.to_dict() if school_snapshot.exists else None
    if not school or school.get("status") != "active":
        raise HTTPException(status_code=409, detail="현재 가입 신청을 받을 수 없는 학교입니다.")
    return {"school_id": invite["school_id"], "school_name": str(school.get("name", ""))[:160],
            "region": str(school.get("region", ""))[:160]}


def create_teacher_application(invite_code: str, name: str, email: str, db=None) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()
    invite_id, token_hash = _parse_invite_code(invite_code)
    # Release seats held by expired requests before checking invite capacity.
    try:
        expire_stale_requests_for_invite(invite_id, db=db)
    except Exception:
        logger.warning("Failed to expire stale join requests before creating an application for invite %s", invite_id)
    request_id = "req_" + secrets.token_urlsafe(18)
    applicant_key = secrets.token_urlsafe(32)
    email = email.strip().casefold()
    name = name.strip()
    email_hash = _email_hash(email)
    now = _now()
    now_iso = _iso(now)
    expires_iso = _iso(now + REQUEST_TTL)

    def _txn(transaction):
        invite_ref = db.collection(INVITES).document(invite_id)
        invite_snap = invite_ref.get(transaction=transaction)
        invite = invite_snap.to_dict() if invite_snap.exists else None
        if not invite or not _valid_invite(invite, token_hash, now):
            raise HTTPException(status_code=409, detail="학교 초대 코드가 만료되었거나 사용할 수 없습니다.")

        school_id = invite.get("school_id", "")
        school_ref = db.collection(SCHOOLS).document(school_id)
        school_snap = school_ref.get(transaction=transaction)
        school = school_snap.to_dict() if school_snap.exists else None
        if not school or school.get("status") != "active":
            raise HTTPException(status_code=409, detail="현재 가입 신청을 받을 수 없는 학교입니다.")

        email_ref = db.collection(EMAIL_INDEX).document(email_hash)
        email_snap = email_ref.get(transaction=transaction)
        if email_snap.exists:
            index = email_snap.to_dict() or {}
            active_id = index.get("active_request_id")
            old_ref = db.collection(REQUESTS).document(active_id) if active_id else None
            old_snap = old_ref.get(transaction=transaction) if old_ref else None
            old = old_snap.to_dict() if old_snap and old_snap.exists else None
            if old and old.get("status") in {"pending", "approved", "completing", "completed"}:
                if old.get("status") != "pending" or (_parse(old.get("request_expires_at")) or now) > now:
                    raise HTTPException(status_code=409, detail="이 이메일 주소로 진행 중이거나 완료된 가입 신청이 있습니다.")

        doc = {
            "schema_version": 1, "request_id": request_id, "school_id": school_id,
            "invite_id": invite_id, "invite_generation": int(invite.get("generation", 0)),
            "name": name, "email": email, "email_hash": email_hash,
            "applicant_key_hash": _applicant_hash(applicant_key), "status": "pending",
            "request_expires_at": expires_iso, "approval_expires_at": None,
            "approval_revision": None, "decided_by_admin_uid": None, "decided_at": None,
            "public_reason": None, "internal_note": None, "capacity_reserved": False,
            "completed_teacher_id": None, "completed_uid": None, "revision": 1,
            "created_at": now_iso, "updated_at": now_iso,
        }
        transaction.create(db.collection(REQUESTS).document(request_id), doc)
        transaction.set(email_ref, {
            "schema_version": 1, "email_hash": email_hash, "active_request_id": request_id,
            "school_id": school_id, "status": "pending", "updated_at": now_iso,
        })
        record_audit_event(
            admin_uid="system:teacher-application", action="teacher_application.submit",
            target_type="join_request", target_id=request_id,
            after_summary={"school_id": school_id, "status": "pending"},
            result="success", transaction=transaction, db=db,
        )
        return {"request_id": request_id, "applicant_key": applicant_key,
                "request_expires_at": expires_iso, "school_name": school.get("name", "")}

    return run_in_transaction(db, _txn)


def _load_request(request_id: str, applicant_key: str, db):
    if not isinstance(request_id, str) or not request_id.startswith("req_") or len(request_id) > 100:
        raise HTTPException(status_code=404, detail="가입 신청을 찾을 수 없습니다.")
    snapshot = db.collection(REQUESTS).document(request_id).get()
    data = snapshot.to_dict() if snapshot.exists else None
    if not data or not hmac.compare_digest(str(data.get("applicant_key_hash", "")), _applicant_hash(applicant_key)):
        raise HTTPException(status_code=404, detail="가입 신청을 찾을 수 없습니다.")
    return data


def get_teacher_application_status(request_id: str, applicant_key: str, db=None) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()
    data = _load_request(request_id, applicant_key, db)
    school = db.collection(SCHOOLS).document(data.get("school_id", "")).get()
    school_data = school.to_dict() if school.exists else {}
    status = data.get("status", "pending")
    if status == "pending" and (_parse(data.get("request_expires_at")) or _now()) <= _now():
        status = "expired"
    if status in {"approved", "completing"} and (_parse(data.get("approval_expires_at")) or _now()) <= _now():
        status = "expired"
    return {
        "request_id": request_id, "status": status, "name": data.get("name", ""),
        "email": data.get("email", ""), "school_name": (school_data or {}).get("name", ""),
        "approval_expires_at": data.get("approval_expires_at"),
        "approval_revision": data.get("approval_revision"),
        "public_reason": data.get("public_reason"),
        "completed_teacher_id": data.get("completed_teacher_id"),
        "completed_uid": data.get("completed_uid"),
    }


def withdraw_teacher_application(request_id: str, applicant_key: str, db=None) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()
    now = _now()
    now_iso = _iso(now)

    def _txn(transaction):
        req_ref = db.collection(REQUESTS).document(request_id)
        req_snap = req_ref.get(transaction=transaction)
        req = req_snap.to_dict() if req_snap.exists else None
        if not req or not hmac.compare_digest(
                str(req.get("applicant_key_hash", "")), _applicant_hash(applicant_key)):
            raise HTTPException(status_code=404, detail="가입 신청을 찾을 수 없습니다.")
        if req.get("status") == "withdrawn":
            return {"success": True, "status": "withdrawn", "idempotent": True}
        if req.get("status") not in {"pending", "approved"}:
            raise HTTPException(status_code=409, detail="현재 상태에서는 신청을 취소할 수 없습니다.")

        invite_ref = db.collection(INVITES).document(req.get("invite_id", ""))
        invite_snap = invite_ref.get(transaction=transaction) if req.get("capacity_reserved") else None
        invite = invite_snap.to_dict() if invite_snap and invite_snap.exists else None
        if req.get("capacity_reserved") and (
                not invite or int(invite.get("reserved_uses", 0)) < 1):
            raise HTTPException(status_code=503, detail="가입 승인 예약을 확인할 수 없습니다.")

        updated = dict(req)
        updated.update({"status": "withdrawn", "capacity_reserved": False,
                        "revision": int(req.get("revision", 0)) + 1, "updated_at": now_iso})
        transaction.set(req_ref, updated)
        if req.get("capacity_reserved"):
            invite_updated = dict(invite)
            invite_updated.update({"reserved_uses": int(invite["reserved_uses"]) - 1,
                                   "revision": int(invite.get("revision", 0)) + 1,
                                   "updated_at": now_iso})
            transaction.set(invite_ref, invite_updated)
        email_ref = db.collection(EMAIL_INDEX).document(req.get("email_hash", ""))
        email_snap = email_ref.get(transaction=transaction)
        email_index = email_snap.to_dict() if email_snap.exists else None
        if email_index and email_index.get("active_request_id") == request_id:
            transaction.delete(email_ref)
        record_audit_event(
            admin_uid="system:teacher-application", action="teacher_application.withdraw",
            target_type="join_request", target_id=request_id,
            before_summary={"status": req.get("status")},
            after_summary={"status": "withdrawn", "school_id": req.get("school_id")},
            result="success", transaction=transaction, db=db,
        )
        return {"success": True, "status": "withdrawn", "idempotent": False}

    return run_in_transaction(db, _txn)


def claim_teacher_registration(request_id: str, applicant_key: str, email: str,
                               approval_revision: int, db=None) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()
    now = _now()
    claim_id = hmac.new(applicant_key.encode("utf-8"),
                        ("teacher-registration:" + request_id).encode("utf-8"), hashlib.sha256).hexdigest()
    def _txn(transaction):
        req_ref = db.collection(REQUESTS).document(request_id)
        req_snap = req_ref.get(transaction=transaction)
        data = req_snap.to_dict() if req_snap.exists else None
        if not data or not hmac.compare_digest(str(data.get("applicant_key_hash", "")), _applicant_hash(applicant_key)):
            raise HTTPException(status_code=404, detail="가입 신청을 찾을 수 없습니다.")
        if str(data.get("email", "")).casefold() != email.strip().casefold():
            raise HTTPException(status_code=409, detail="이메일 주소와 일치하지 않습니다.")
        if data.get("approval_revision") != approval_revision:
            raise HTTPException(status_code=409, detail="가입 승인 정보가 변경되었습니다. 신청 상태를 다시 확인해 주세요.")
        if data.get("status") not in {"approved", "completing", "completed"}:
            raise HTTPException(status_code=409, detail="관리자 승인이 완료된 뒤 계정을 만들 수 있습니다.")
        approval_expiry = _parse(data.get("approval_expires_at"))
        if data.get("status") != "completed" and (approval_expiry is None or approval_expiry <= now):
            raise HTTPException(status_code=409, detail="가입 승인이 만료되었습니다. 관리자에게 다시 문의해 주세요.")
        school_ref = db.collection(SCHOOLS).document(data.get("school_id", ""))
        school_snap = school_ref.get(transaction=transaction)
        school = school_snap.to_dict() if school_snap.exists else None
        if not school or school.get("status") != "active":
            raise HTTPException(status_code=409, detail="현재 가입을 완료할 수 없는 학교입니다.")
        signup_id = _signup_job_id(data)
        job_ref = db.collection(SIGNUP_JOBS).document(signup_id)
        job_snap = job_ref.get(transaction=transaction)
        job = job_snap.to_dict() if job_snap.exists else None
        if data.get("status") == "completed" and not job:
            raise HTTPException(status_code=503, detail="가입 완료 기록을 확인할 수 없습니다.")

        if not job:
            candidate_uid = secrets.token_urlsafe(24)
            fingerprint = hashlib.sha256(json.dumps({
                "request_id": request_id, "email_hash": data["email_hash"],
                "approval_revision": data.get("approval_revision"),
            }, sort_keys=True).encode("utf-8")).hexdigest()
            job = {
                "schema_version": 1, "signup_request_id": signup_id,
                "join_request_id": request_id, "approval_revision": int(data.get("approval_revision", 0)),
                "email_hash": data["email_hash"], "request_fingerprint": fingerprint,
                "invite_id": data["invite_id"], "school_id": data["school_id"],
                "status": "processing", "processing_until": _iso(now + COMPLETION_LEASE),
                "auth_candidate_uid": candidate_uid, "cleanup_status": None,
                "created_at": _iso(now), "updated_at": _iso(now),
            }
            transaction.create(job_ref, job)
        elif job.get("join_request_id") != request_id or job.get("email_hash") != data.get("email_hash"):
            raise HTTPException(status_code=409, detail="가입 처리 작업이 다른 신청과 일치하지 않습니다.")
        elif job.get("status") not in {"processing", "auth_created", "completed"}:
            raise HTTPException(status_code=409, detail="가입 완료 작업을 다시 시작할 수 없습니다. 관리자에게 문의해 주세요.")
        elif job.get("status") == "processing":
            lease = _parse(job.get("processing_until"))
            if lease is not None and lease > now:
                raise HTTPException(status_code=409, detail="가입 처리가 진행 중입니다. 잠시 후 다시 시도해 주세요.")

        if data.get("status") != "completed":
            if job_snap.exists:
                transaction.update(job_ref, {"processing_until": _iso(now + COMPLETION_LEASE), "updated_at": _iso(now)})
            transaction.update(req_ref, {
                "status": "completing",
                "revision": int(data.get("revision", 0)) + 1, "updated_at": _iso(now),
            })
        return {"request_id": request_id, "claim_id": claim_id, "school_id": data["school_id"],
                "school_name": school.get("name", ""), "name": data["name"], "email": data["email"],
                "signup_request_id": signup_id, "auth_candidate_uid": job["auth_candidate_uid"],
                "approval_revision": data.get("approval_revision"), "status": data.get("status")}

    return run_in_transaction(db, _txn)


def complete_teacher_registration(request_id: str, applicant_key: str, claim_id: str,
                                  teacher_id: str, uid: str, email: str, db=None) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()
    expected_claim = hmac.new(applicant_key.encode("utf-8"),
                              ("teacher-registration:" + request_id).encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_claim, claim_id):
        raise HTTPException(status_code=403, detail="가입 완료 권한을 확인할 수 없습니다.")
    now = _now()
    now_iso = _iso(now)

    def _txn(transaction):
        req_ref = db.collection(REQUESTS).document(request_id)
        req_snap = req_ref.get(transaction=transaction)
        req = req_snap.to_dict() if req_snap.exists else None
        if not req or not hmac.compare_digest(str(req.get("applicant_key_hash", "")), _applicant_hash(applicant_key)):
            raise HTTPException(status_code=404, detail="가입 신청을 찾을 수 없습니다.")
        if req.get("status") == "completed":
            if req.get("completed_teacher_id") == teacher_id and req.get("completed_uid") == uid:
                return {"request_id": request_id, "teacher_id": teacher_id, "school_id": req.get("school_id"),
                        "status": "completed", "idempotent": True}
            raise HTTPException(status_code=409, detail="이미 다른 교사 계정으로 가입이 완료되었습니다.")
        if req.get("status") != "completing":
            raise HTTPException(status_code=409, detail="가입 완료 확인이 만료되었습니다. 상태를 다시 확인해 주세요.")
        if req.get("email", "").casefold() != email.strip().casefold():
            raise HTTPException(status_code=409, detail="이메일 주소와 일치하지 않습니다.")
        approval_expiry = _parse(req.get("approval_expires_at"))
        if approval_expiry is None or approval_expiry <= now:
            raise HTTPException(status_code=409, detail="가입 승인이 만료되었습니다. 관리자에게 다시 문의해 주세요.")

        invite_ref = db.collection(INVITES).document(req["invite_id"])
        invite_snap = invite_ref.get(transaction=transaction)
        invite = invite_snap.to_dict() if invite_snap.exists else None
        school_ref = db.collection(SCHOOLS).document(req["school_id"])
        school_snap = school_ref.get(transaction=transaction)
        school = school_snap.to_dict() if school_snap.exists else None
        membership_ref = db.collection(MEMBERSHIPS).document(teacher_id)
        membership_snap = membership_ref.get(transaction=transaction)
        signup_id = _signup_job_id(req)
        job_ref = db.collection(SIGNUP_JOBS).document(signup_id)
        job_snap = job_ref.get(transaction=transaction)
        job = job_snap.to_dict() if job_snap.exists else None
        if not invite or not school or school.get("status") != "active":
            raise HTTPException(status_code=409, detail="학교 가입 정보를 확인할 수 없습니다.")
        if (not job or job.get("join_request_id") != request_id
                or job.get("auth_candidate_uid") != uid
                or job.get("status") not in {"processing", "auth_created"}):
            raise HTTPException(status_code=409, detail="가입 계정 생성 작업을 확인할 수 없습니다.")
        if membership_snap.exists:
            old = membership_snap.to_dict() or {}
            if old.get("uid") != uid or old.get("school_id") != req["school_id"]:
                raise HTTPException(status_code=409, detail="교사 계정의 기존 학교 소속과 충돌합니다.")

        membership = {
            "schema_version": 1, "teacher_id": teacher_id, "uid": uid,
            "school_id": req["school_id"], "state": "active", "joined_at": now_iso,
            "invite_id": req["invite_id"], "display_name": req["name"],
            "masked_email": _mask_email(email), "revision": 1, "updated_at": now_iso,
        }
        reserved = int(invite.get("reserved_uses", 0))
        updated_invite = dict(invite)
        updated_invite.update({"reserved_uses": max(0, reserved - (1 if req.get("capacity_reserved") else 0)),
                               "successful_uses": int(invite.get("successful_uses", 0)) + 1,
                               "revision": int(invite.get("revision", 0)) + 1, "updated_at": now_iso})
        updated_req = dict(req)
        updated_req.update({"status": "completed", "completed_teacher_id": teacher_id,
                            "completed_uid": uid, "capacity_reserved": False,
                            "revision": int(req.get("revision", 0)) + 1, "updated_at": now_iso})
        updated_job = dict(job)
        updated_job.update({"status": "completed", "processing_until": now_iso,
                            "updated_at": now_iso, "cleanup_status": None})
        email_ref = db.collection(EMAIL_INDEX).document(req["email_hash"])
        transaction.set(membership_ref, membership)
        transaction.set(invite_ref, updated_invite)
        transaction.set(req_ref, updated_req)
        transaction.set(email_ref, {"schema_version": 1, "email_hash": req["email_hash"],
                                     "active_request_id": request_id, "school_id": req["school_id"],
                                     "status": "completed", "updated_at": now_iso})
        transaction.set(job_ref, updated_job)
        record_audit_event(
            admin_uid="system:teacher-registration", action="teacher_application.complete",
            target_type="join_request", target_id=request_id,
            before_summary={"status": "completing"},
            after_summary={"status": "completed", "school_id": req["school_id"], "teacher_id": teacher_id},
            result="success", transaction=transaction, db=db,
        )
        return {"request_id": request_id, "teacher_id": teacher_id,
                "school_id": req["school_id"], "status": "completed", "idempotent": False}

    return run_in_transaction(db, _txn)


def mark_teacher_auth_created(request_id: str, applicant_key: str, claim_id: str,
                               uid: str, db=None) -> Dict[str, Any]:
    if db is None:
        db = get_firestore_client()
    expected_claim = hmac.new(applicant_key.encode("utf-8"),
                              ("teacher-registration:" + request_id).encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_claim, claim_id):
        raise HTTPException(status_code=403, detail="가입 완료 권한을 확인할 수 없습니다.")
    now = _now()

    def _txn(transaction):
        req_ref = db.collection(REQUESTS).document(request_id)
        req_snap = req_ref.get(transaction=transaction)
        req = req_snap.to_dict() if req_snap.exists else None
        signup_id = _signup_job_id(req or {"request_id": request_id})
        job_ref = db.collection(SIGNUP_JOBS).document(signup_id)
        job_snap = job_ref.get(transaction=transaction)
        job = job_snap.to_dict() if job_snap.exists else None
        if not req or not hmac.compare_digest(str(req.get("applicant_key_hash", "")), _applicant_hash(applicant_key)):
            raise HTTPException(status_code=404, detail="가입 신청을 찾을 수 없습니다.")
        if (not job or job.get("auth_candidate_uid") != uid
                or req.get("status") not in {"completing", "completed"}):
            raise HTTPException(status_code=409, detail="가입 계정 생성 작업을 확인할 수 없습니다.")
        if job.get("status") == "completed":
            return {"signup_request_id": signup_id, "status": "completed"}
        if job.get("status") not in {"processing", "auth_created"}:
            raise HTTPException(status_code=409, detail="가입 계정 생성 작업을 다시 시작할 수 없습니다.")
        transaction.update(job_ref, {"status": "auth_created", "updated_at": _iso(now)})
        return {"signup_request_id": signup_id, "status": "auth_created"}

    return run_in_transaction(db, _txn)


def _mask_email(email: str) -> str:
    local, sep, domain = email.partition("@")
    if not sep:
        return ""
    return (local[:2] if len(local) >= 3 else local[:1]) + "***@" + domain
