import base64
import hashlib
import hmac
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException
from google.cloud.firestore_v1.base_query import FieldFilter
from api.config import settings
from api.firebase_init import get_firestore_client
from api.integrations.teacher_directory import (
    TEACHER_APP_SYNC_MESSAGE, get_teacher_record, project_teacher_membership,
)
from api.models.errors import AdminAppException, SchoolNotFoundException
from api.repositories.audit import record_audit_event
from api.repositories.firestore import run_in_transaction
from api.repositories.operations import check_and_reserve_operation, complete_operation_in_transaction
from api.repositories.pagination import apply_cursor, decode_cursor, encode_cursor, get_query_count

MEMBERSHIPS_COLLECTION = "schoolMemberships"
SCHOOLS_COLLECTION = "schools"
AUDIT_COLLECTION = "adminAuditLogs"

PREVIEW_MAX_AGE_SECONDS = 900  # 15 minutes

def _get_preview_secret() -> bytes:
    return settings.membership_preview_secret.encode("utf-8")

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()

def _now_epoch() -> int:
    return int(datetime.now(timezone.utc).timestamp())

def _mask_email(email: str) -> str:
    if not email or "@" not in email:
        return ""
    local, _, domain = email.partition("@")
    if not domain:
        return ""
    visible = local[:1] if len(local) < 3 else local[:2]
    return visible + "***@" + domain

def generate_preview_token(
    teacher_id: str,
    school_id: str,
    expected_revision: int,
    exp_epoch: int,
) -> Tuple[str, str]:
    payload = {
        "teacher_id": teacher_id,
        "school_id": school_id,
        "expected_revision": expected_revision,
        "exp": exp_epoch,
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload, sort_keys=True).encode("utf-8")).decode("utf-8")
    sig = hmac.new(_get_preview_secret(), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    preview_token = f"{raw}.{sig}"
    preview_hash = hashlib.sha256(f"{teacher_id}:{school_id}:{expected_revision}:{exp_epoch}".encode("utf-8")).hexdigest()
    return preview_token, preview_hash

def verify_preview_token(
    preview_token: str,
    teacher_id: str,
    school_id: str,
    expected_revision: int,
) -> Dict[str, Any]:
    try:
        parts = preview_token.split(".")
        if len(parts) != 2:
            raise ValueError("Token structure invalid")
        raw, sig = parts
        expected_sig = hmac.new(_get_preview_secret(), raw.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            raise ValueError("Signature mismatch")
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("utf-8")).decode("utf-8"))
    except Exception:
        raise AdminAppException(
            code="INVALID_PREVIEW_TOKEN",
            message="유효하지 않거나 위변조된 미리보기 토큰입니다.",
            status_code=400,
            retryable=False,
        )

    now = _now_epoch()
    if payload.get("exp", 0) < now:
        raise AdminAppException(
            code="PREVIEW_EXPIRED",
            message="미리보기 유효기간(15분)이 만료되었습니다. 다시 미리보기를 진행해 주세요.",
            status_code=409,
            retryable=True,
        )

    if (
        payload.get("teacher_id") != teacher_id
        or payload.get("school_id") != school_id
        or payload.get("expected_revision") != expected_revision
    ):
        raise AdminAppException(
            code="PREVIEW_MISMATCH",
            message="미리보기 대상(교사, 학교, 버전)과 확정 요청이 일치하지 않습니다.",
            status_code=409,
            retryable=False,
        )

    return payload

def list_school_members(
    school_id: str,
    state: Optional[str] = None,
    page_size: int = 20,
    cursor: Optional[str] = None,
    db = None,
) -> Tuple[List[Dict[str, Any]], int, Optional[str], bool]:
    """
    Paginated directory lookup of teacher memberships for a given school.
    Enforces school isolation, bounded query limits, cursor pagination, and
    minimal projected fields (no invite plaintext, auth tokens, student/class data).
    """
    if db is None:
        db = get_firestore_client()

    # 1. School existence check
    school_ref = db.collection(SCHOOLS_COLLECTION).document(school_id)
    school_snap = school_ref.get()
    if not school_snap.exists:
        raise SchoolNotFoundException(f"학교({school_id})를 찾을 수 없습니다.")

    # 2. Build filtered, ordered Firestore query
    query = db.collection(MEMBERSHIPS_COLLECTION).where("school_id", "==", school_id)
    current_filters: Dict[str, Any] = {"school_id": school_id}

    if state:
        query = query.where("state", "==", state)
        current_filters["state"] = state

    # Total count using native aggregation count()
    total_count = get_query_count(query)

    # Order by joined_at DESC, document ID DESC for stable cursor
    query = query.order_by("joined_at", direction="DESCENDING").order_by("__name__", direction="DESCENDING")

    # Apply cursor if present
    if cursor:
        cursor_data = decode_cursor(
            cursor_str=cursor,
            current_filters=current_filters,
            expected_sort_field="joined_at",
        )
        query = apply_cursor(query, cursor_data)

    bounded_limit = min(max(page_size, 1), 100)
    query = query.limit(bounded_limit + 1)

    docs = list(query.stream())
    has_more = len(docs) > bounded_limit
    page_docs = docs[:bounded_limit]

    members: List[Dict[str, Any]] = []
    for d in page_docs:
        data = d.to_dict() or {}
        # Strictly project only safe administrative fields
        members.append({
            "teacher_id": d.id,
            "school_id": data.get("school_id", school_id),
            "state": data.get("state", "active"),
            "display_name": data.get("display_name"),
            "masked_email": data.get("masked_email"),
            "joined_at": data.get("joined_at", ""),
            "revision": data.get("revision", 1),
        })

    next_cursor = None
    if has_more and page_docs:
        last_doc = page_docs[-1]
        last_data = last_doc.to_dict() or {}
        next_cursor = encode_cursor(
            sort_field="joined_at",
            sort_value=last_data.get("joined_at", ""),
            last_doc_id=last_doc.id,
            filters=current_filters,
        )

    return members, total_count, next_cursor, has_more

def preview_membership_link(
    teacher_id: str,
    school_id: str,
    db = None,
) -> Dict[str, Any]:
    """
    Previews the impact of linking an existing teacher to a specific school.
    Verifies school active status, teacher existence, and current membership.
    Never auto-links based on names or emails.
    """
    if db is None:
        db = get_firestore_client()

    # 1. School check
    school_ref = db.collection(SCHOOLS_COLLECTION).document(school_id)
    school_snap = school_ref.get()
    if not school_snap.exists:
        raise SchoolNotFoundException(f"학교({school_id})를 찾을 수 없습니다.")
    school_data = school_snap.to_dict() or {}
    if school_data.get("status") != "active":
        raise AdminAppException(
            code="SCHOOL_NOT_ACTIVE",
            message="활성(active) 상태의 학교에만 교사 소속을 연결할 수 있습니다.",
            status_code=409,
            retryable=False,
        )

    # 2. Teacher check
    teacher_data = get_teacher_record(teacher_id)
    if teacher_data.get("active") is not True:
        raise AdminAppException(
            code="TEACHER_INACTIVE",
            message="해당 교사 계정은 비활성화 상태입니다.",
            status_code=409,
            retryable=False,
        )

    # 3. Existing membership check
    membership_ref = db.collection(MEMBERSHIPS_COLLECTION).document(teacher_id)
    membership_snap = membership_ref.get()
    if membership_snap.exists:
        m_data = membership_snap.to_dict() or {}
        current_state = m_data.get("state", "legacy_unassigned")
        current_school_id = m_data.get("school_id")
        expected_revision = int(m_data.get("revision", 1))

        # Check existing active affiliation (Section 4.3/4.4: 1 active membership per teacher, inter-school transfer is separate)
        if current_state == "active":
            if current_school_id == school_id:
                raise AdminAppException(
                    code="ALREADY_AFFILIATED_SAME_SCHOOL",
                    message="해당 교사는 이미 본 학교에 활성 소속되어 있습니다.",
                    status_code=409,
                    retryable=False,
                )
            else:
                raise AdminAppException(
                    code="ALREADY_AFFILIATED_ANOTHER_SCHOOL",
                    message="이미 다른 학교에 활성 소속되어 있는 교사입니다. 학교 간 전근/이동은 별도 절차로 진행되어야 합니다.",
                    status_code=409,
                    retryable=False,
                )
    else:
        current_state = "legacy_unassigned"
        current_school_id = None
        expected_revision = 0

    exp_epoch = _now_epoch() + PREVIEW_MAX_AGE_SECONDS
    expires_at_iso = datetime.fromtimestamp(exp_epoch, tz=timezone.utc).isoformat()

    preview_token, preview_hash = generate_preview_token(
        teacher_id=teacher_id,
        school_id=school_id,
        expected_revision=expected_revision,
        exp_epoch=exp_epoch,
    )

    return {
        "teacher_id": teacher_id,
        "teacher_name": teacher_data.get("name", "미상 교사"),
        "masked_email": _mask_email(teacher_data.get("email", "")),
        "school_id": school_id,
        "school_name": school_data.get("name", ""),
        "current_state": current_state,
        "current_school_id": current_school_id,
        "target_state": "active",
        "preview_token": preview_token,
        "preview_hash": preview_hash,
        "expected_revision": expected_revision,
        "expires_at": expires_at_iso,
    }

def commit_membership_link(
    request_id: str,
    teacher_id: str,
    school_id: str,
    preview_token: str,
    expected_revision: int,
    admin_uid: str,
    db = None,
) -> Dict[str, Any]:
    """
    Atomically links an existing teacher to a verified school in a Firestore transaction.
    Guarantees:
      - Valid, unexpired preview token matching teacher_id, school_id, and expected revision
      - Target school is active
      - Target teacher exists and is active
      - Revision matching (prevents stale overwrites)
      - Idempotent request_id tracking
      - Audit log creation in same atomic boundary
      - Plaintext credentials and classroom assets are never touched
    """
    if db is None:
        db = get_firestore_client()

    # 1. Preview token verification
    verify_preview_token(
        preview_token=preview_token,
        teacher_id=teacher_id,
        school_id=school_id,
        expected_revision=expected_revision,
    )

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    payload_dict = {
        "teacher_id": teacher_id,
        "school_id": school_id,
        "expected_revision": expected_revision,
    }

    # The school directory is a separate database/service. Resolve the teacher
    # immediately before the local transaction; cross-database atomic locking is
    # intentionally not claimed. The membership write remains atomic in this DB.
    teacher_data = get_teacher_record(teacher_id)

    school_name_holder: Dict[str, str] = {}

    def _txn_commit(transaction):
        # A. Idempotency reservation check inside transaction
        existing_result_id = check_and_reserve_operation(
            transaction=transaction,
            admin_uid=admin_uid,
            operation="membership_link",
            request_id=request_id,
            payload_data=payload_dict,
            db=db,
        )
        school_name_holder.clear()
        if existing_result_id:
            existing_snap = db.collection(MEMBERSHIPS_COLLECTION).document(teacher_id).get(transaction=transaction)
            if existing_snap.exists:
                return existing_snap.to_dict()

        # B. Read and lock school
        school_ref = db.collection(SCHOOLS_COLLECTION).document(school_id)
        school_snap = school_ref.get(transaction=transaction)
        if not school_snap.exists:
            raise SchoolNotFoundException(f"학교({school_id})를 찾을 수 없습니다.")
        school_data = school_snap.to_dict() or {}
        if school_data.get("status") != "active":
            raise AdminAppException(
                code="SCHOOL_NOT_ACTIVE",
                message="활성(active) 상태의 학교에만 교사 소속을 연결할 수 있습니다.",
                status_code=409,
                retryable=False,
            )

        school_name_holder["name"] = school_data.get("name", "")

        # C. Teacher identity was freshly checked by the authenticated directory API.
        if teacher_data.get("active") is not True:
            raise AdminAppException(
                code="TEACHER_INACTIVE",
                message="해당 교사 계정은 비활성화 상태입니다.",
                status_code=409,
                retryable=False,
            )

        # D. Read and lock existing membership
        membership_ref = db.collection(MEMBERSHIPS_COLLECTION).document(teacher_id)
        membership_snap = membership_ref.get(transaction=transaction)

        if membership_snap.exists:
            m_data = membership_snap.to_dict() or {}
            curr_rev = int(m_data.get("revision", 0))
            if curr_rev != expected_revision:
                raise AdminAppException(
                    code="REVISION_CONFLICT",
                    message="소속 정보의 버전이 변경되었습니다. 다시 미리보기를 진행해 주세요.",
                    status_code=409,
                    retryable=False,
                )

            curr_state = m_data.get("state")
            curr_school_id = m_data.get("school_id")

            # Check existing active affiliation in transaction
            if curr_state == "active":
                if curr_school_id == school_id:
                    raise AdminAppException(
                        code="ALREADY_AFFILIATED_SAME_SCHOOL",
                        message="해당 교사는 이미 본 학교에 활성 소속되어 있습니다.",
                        status_code=409,
                        retryable=False,
                    )
                else:
                    raise AdminAppException(
                        code="ALREADY_AFFILIATED_ANOTHER_SCHOOL",
                        message="이미 다른 학교에 활성 소속되어 있는 교사입니다. 학교 간 전근/이동은 별도 절차로 진행되어야 합니다.",
                        status_code=409,
                        retryable=False,
                    )

            existing_joined_at = m_data.get("joined_at")
            next_rev = curr_rev + 1
        else:
            if expected_revision != 0:
                raise AdminAppException(
                    code="REVISION_CONFLICT",
                    message="소속 정보의 버전이 변경되었습니다. 다시 미리보기를 진행해 주세요.",
                    status_code=409,
                    retryable=False,
                )
            existing_joined_at = None
            next_rev = 1

        # E. Construct updated membership document
        new_membership = {
            "schema_version": 1,
            "teacher_id": teacher_id,
            "uid": teacher_data.get("uid", ""),
            "school_id": school_id,
            "state": "active",
            "joined_at": existing_joined_at or now_iso,
            "invite_id": None,
            "display_name": teacher_data.get("name", ""),
            "masked_email": _mask_email(teacher_data.get("email", "")),
            "revision": next_rev,
            "updated_at": now_iso,
        }

        # F. Write membership
        transaction.set(membership_ref, new_membership)

        # G. Write audit log
        record_audit_event(
            admin_uid=admin_uid,
            action="membership.link",
            target_type="teacher",
            target_id=teacher_id,
            before_summary={"state": m_data.get("state", "legacy_unassigned") if membership_snap.exists else "legacy_unassigned"},
            after_summary={
                "school_id": school_id,
                "school_name": school_data.get("name", ""),
                "state": "active",
                "revision": next_rev,
            },
            result="success",
            request_id=request_id,
            transaction=transaction,
            db=db,
        )

        # H. Complete operation idempotency record
        complete_operation_in_transaction(
            transaction=transaction,
            admin_uid=admin_uid,
            operation="membership_link",
            request_id=request_id,
            payload_data=payload_dict,
            result_id=teacher_id,
            db=db,
        )

        return new_membership

    membership = run_in_transaction(db, _txn_commit)

    # The registry is confirmed. Copy it to the teacher service outside the
    # transaction; a failure here is reported, never raised.
    school_name = school_name_holder.get("name")
    if school_name is None:  # idempotent replay: the transaction did not read the school
        school_snap = db.collection(SCHOOLS_COLLECTION).document(school_id).get()
        school_name = (school_snap.to_dict() or {}).get("name", "") if school_snap.exists else ""
    synced, error_message, error_code = _project_and_audit(
        request_id=request_id, teacher_id=teacher_id, school_id=school_id,
        school_name=school_name, membership=membership, admin_uid=admin_uid, db=db,
    )
    result = dict(membership)
    result["teacher_app_synced"] = synced
    result["teacher_app_error"] = error_message
    result["teacher_app_error_code"] = error_code
    return result


def _project_and_audit(
    request_id: str, teacher_id: str, school_id: str, school_name: str,
    membership: Dict[str, Any], admin_uid: str, db,
) -> Tuple[bool, Optional[str], Optional[str]]:
    """Call the teacher service and audit the outcome. Never raises."""
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    try:
        project_teacher_membership(
            teacher_id,
            school_id=school_id,
            school_name=school_name,
            joined_at=str(membership.get("joined_at", "")),
            revision=int(membership.get("revision", 1)),
        )
    except AdminAppException as exc:
        error_message, error_code = exc.message, exc.code
    except Exception:
        error_message = TEACHER_APP_SYNC_MESSAGE
        error_code = "TEACHER_APP_SYNC_FAILED"
    synced = error_code is None
    summary = {"school_id": school_id}
    if error_code:
        summary["error_code"] = error_code
    try:
        record_audit_event(
            admin_uid=admin_uid,
            action="membership.teacher_app_sync",
            target_type="teacher",
            target_id=teacher_id,
            after_summary=summary,
            result="success" if synced else "failure",
            request_id=request_id,
            db=db,
        )
    except Exception:
        pass  # an audit write problem must not turn a confirmed link into an error
    return synced, error_message, error_code


def sync_membership_projection(
    request_id: str,
    teacher_id: str,
    school_id: str,
    admin_uid: str,
    db = None,
) -> Dict[str, Any]:
    """Re-send an already confirmed registry membership to the teacher service."""
    if db is None:
        db = get_firestore_client()

    membership_snap = db.collection(MEMBERSHIPS_COLLECTION).document(teacher_id).get()
    membership = (membership_snap.to_dict() or {}) if membership_snap.exists else {}
    if membership.get("state") != "active" or membership.get("school_id") != school_id:
        raise AdminAppException(
            code="MEMBERSHIP_NOT_ACTIVE",
            message="해당 학교에 활성 소속된 교사만 교사 앱에 다시 반영할 수 있습니다.",
            status_code=409,
            retryable=False,
        )
    school_snap = db.collection(SCHOOLS_COLLECTION).document(school_id).get()
    if not school_snap.exists:
        raise SchoolNotFoundException(f"학교({school_id})를 찾을 수 없습니다.")
    school_name = (school_snap.to_dict() or {}).get("name", "")

    synced, error_message, error_code = _project_and_audit(
        request_id=request_id, teacher_id=teacher_id, school_id=school_id,
        school_name=school_name, membership=membership, admin_uid=admin_uid, db=db,
    )
    if not synced:
        conflict = error_code != "TEACHER_APP_SYNC_FAILED"
        raise AdminAppException(
            code=error_code, message=error_message,
            status_code=409 if conflict else 502, retryable=not conflict,
        )
    return membership
