"""School sign-up applications reviewed by platform operators.

A school applies through the classroom (teacher) service, naming the person who
will be its school administrator. An operator approves or rejects the
application. Approval creates the school and then issues the school
administrator account; the school ID is stored on the application first so a
failed account issuance can be retried without creating a second school.
"""
import hashlib
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from api.firebase_init import get_firestore_client
from api.repositories.audit import record_audit_event
from api.repositories.firestore import run_in_transaction

COLLECTION = "schoolApplications"
EMAIL_INDEX = "schoolApplicationEmailIndex"
STATUSES = ("pending", "approved", "rejected")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def email_hash(email: str) -> str:
    return hashlib.sha256(email.strip().casefold().encode("utf-8")).hexdigest()


def create_application(school_name: str, region: str, applicant_name: str, applicant_email: str,
                       institution_code: Optional[str] = None, db=None) -> Dict[str, Any]:
    db = db or get_firestore_client()
    application_id = "sapp_" + secrets.token_urlsafe(12)
    now = _now_iso()
    hashed = email_hash(applicant_email)
    doc = {
        "schema_version": 1,
        "application_id": application_id,
        "school_name": school_name.strip(),
        "region": region.strip(),
        "institution_code": institution_code.strip() if institution_code else None,
        "applicant_name": applicant_name.strip(),
        "applicant_email": applicant_email.strip().casefold(),
        "email_hash": hashed,
        "status": "pending",
        "school_id": None,
        "school_admin_id": None,
        "public_reason": None,
        "decided_by_admin_uid": None,
        "decided_at": None,
        "revision": 1,
        "created_at": now,
        "updated_at": now,
    }

    def _txn(transaction):
        index_ref = db.collection(EMAIL_INDEX).document(hashed)
        index_snap = index_ref.get(transaction=transaction)
        if index_snap.exists and (index_snap.to_dict() or {}).get("status") == "pending":
            raise HTTPException(status_code=409, detail="이 이메일로 검토 중인 학교 신청이 이미 있습니다.")
        transaction.set(db.collection(COLLECTION).document(application_id), doc)
        transaction.set(index_ref, {"active_application_id": application_id, "status": "pending",
                                    "updated_at": now})
        return doc

    return run_in_transaction(db, _txn)


def list_applications(status: str = "pending", limit: int = 100, db=None) -> List[Dict[str, Any]]:
    db = db or get_firestore_client()
    status = status if status in STATUSES else "pending"
    query = db.collection(COLLECTION).where("status", "==", status)
    rows = [snap.to_dict() for snap in query.stream()]
    rows.sort(key=lambda row: row.get("created_at") or "", reverse=True)
    return rows[:limit]


def get_application(application_id: str, db=None) -> Optional[Dict[str, Any]]:
    db = db or get_firestore_client()
    snap = db.collection(COLLECTION).document(application_id).get()
    return snap.to_dict() if snap.exists else None


def _update(application_id: str, expected_revision: int, changes: Dict[str, Any], admin_uid: str,
            action: str, *, final_status: Optional[str] = None, db=None) -> Dict[str, Any]:
    db = db or get_firestore_client()
    now = _now_iso()

    def _txn(transaction):
        ref = db.collection(COLLECTION).document(application_id)
        snap = ref.get(transaction=transaction)
        if not snap.exists:
            raise HTTPException(status_code=404, detail="학교 신청을 찾을 수 없습니다.")
        current = snap.to_dict()
        if current.get("revision") != expected_revision:
            raise HTTPException(status_code=409, detail="신청 내용이 바뀌었습니다. 새로 불러온 뒤 다시 처리해 주세요.")
        if current.get("status") != "pending":
            raise HTTPException(status_code=409, detail="검토 대기 중인 신청만 처리할 수 있습니다.")
        updated = {**current, **changes, "revision": expected_revision + 1, "updated_at": now}
        if final_status:
            updated.update(status=final_status, decided_by_admin_uid=admin_uid, decided_at=now)
            index_ref = db.collection(EMAIL_INDEX).document(current["email_hash"])
            index_snap = index_ref.get(transaction=transaction)
            if index_snap.exists and (index_snap.to_dict() or {}).get("active_application_id") == application_id:
                transaction.set(index_ref, {"active_application_id": application_id,
                                            "status": final_status, "updated_at": now})
        transaction.set(ref, updated)
        record_audit_event(
            admin_uid=admin_uid, action=action, target_type="school_application",
            target_id=application_id,
            before_summary={"status": current.get("status"), "revision": expected_revision},
            after_summary={"status": updated["status"], "revision": updated["revision"],
                           "school_id": updated.get("school_id")},
            result="success", transaction=transaction)
        return updated

    return run_in_transaction(db, _txn)


def attach_school(application_id: str, expected_revision: int, school_id: str, admin_uid: str, db=None):
    return _update(application_id, expected_revision, {"school_id": school_id}, admin_uid,
                   "school_applications.school_created", db=db)


def mark_approved(application_id: str, expected_revision: int, school_admin_id: Optional[str],
                  admin_uid: str, db=None):
    return _update(application_id, expected_revision, {"school_admin_id": school_admin_id}, admin_uid,
                   "school_applications.approve", final_status="approved", db=db)


def reject_application(application_id: str, expected_revision: int, public_reason: Optional[str],
                       admin_uid: str, db=None):
    return _update(application_id, expected_revision, {"public_reason": public_reason}, admin_uid,
                   "school_applications.reject", final_status="rejected", db=db)
