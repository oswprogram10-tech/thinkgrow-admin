"""Resolve a teacher through a minimal server-side directory contract.

Production must never read teacher profiles from the administrator Firestore
database. Local tests keep their isolated mock collection as a test adapter.
"""
import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from api.config import settings
from api.firebase_init import get_firestore_client
from api.models.errors import AdminAppException


def _unavailable():
    return AdminAppException(
        code="TEACHER_DIRECTORY_UNAVAILABLE",
        message="교사 계정 확인 서비스에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.",
        status_code=503,
        retryable=True,
    )


def get_teacher_record(teacher_id: str) -> dict:
    """Return only the identity fields needed for an administrator membership link."""
    if not isinstance(teacher_id, str) or not teacher_id or len(teacher_id) > 128:
        raise AdminAppException(
            code="TEACHER_NOT_FOUND", message="교사 계정을 찾을 수 없습니다.",
            status_code=404, retryable=False,
        )

    if settings.app_env != "production":
        snapshot = get_firestore_client().collection("teachers").document(teacher_id).get()
        if not snapshot.exists:
            raise AdminAppException(
                code="TEACHER_NOT_FOUND", message=f"교사 계정({teacher_id})을 찾을 수 없습니다.",
                status_code=404, retryable=False,
            )
        return snapshot.to_dict() or {}

    if not settings.teacher_directory_url or not settings.teacher_directory_service_account_email:
        raise _unavailable()

    try:
        from google.auth.transport.requests import Request as GoogleRequest
        from google.oauth2 import id_token

        bearer = id_token.fetch_id_token(GoogleRequest(), settings.teacher_directory_url)
        endpoint = (settings.teacher_directory_url
                    + "/api/internal/admin/teachers/" + quote(teacher_id, safe=""))
        request = Request(endpoint, headers={"Authorization": "Bearer " + bearer,
                                             "Accept": "application/json"})
        with urlopen(request, timeout=6) as response:
            data = json.loads(response.read(16 * 1024).decode("utf-8"))
    except HTTPError as error:
        if error.code == 404:
            raise AdminAppException(
                code="TEACHER_NOT_FOUND", message=f"교사 계정({teacher_id})을 찾을 수 없습니다.",
                status_code=404, retryable=False,
            ) from None
        if error.code == 409:
            raise AdminAppException(
                code="TEACHER_INACTIVE", message="해당 교사 계정은 비활성화 상태입니다.",
                status_code=409, retryable=False,
            ) from None
        raise _unavailable() from None
    except (URLError, TimeoutError, ValueError, TypeError, KeyError, ImportError):
        raise _unavailable() from None
    except Exception:
        # Do not expose tokens, account IDs, or upstream response bodies.
        raise _unavailable() from None

    if (not isinstance(data, dict) or data.get("teacher_id") != teacher_id
            or data.get("active") is not True
            or not isinstance(data.get("uid"), str) or not data["uid"]):
        if isinstance(data, dict) and data.get("active") is False:
            raise AdminAppException(
                code="TEACHER_INACTIVE", message="해당 교사 계정은 비활성화 상태입니다.",
                status_code=409, retryable=False,
            )
        raise _unavailable()

    return {
        "uid": data["uid"],
        "name": str(data.get("name", ""))[:120],
        "email": str(data.get("email", ""))[:254],
        "active": True,
    }


TEACHER_APP_SYNC_MESSAGE = (
    "학교 명부에는 연결했지만 교사 앱에 반영하지 못했습니다. "
    "'교사 앱에 다시 반영'을 눌러 주세요."
)

# Conflicts the teacher service reports; the code is passed on, the text is ours.
_PROJECTION_CONFLICTS = {
    "TEACHER_ALREADY_AFFILIATED": "해당 교사는 교사 앱에서 이미 다른 학교에 소속되어 있습니다.",
    "TEACHER_INACTIVE": "해당 교사 계정은 비활성화 상태입니다.",
    "SCHOOL_DATA_CONFLICT": "교사 앱의 학교 정보가 관리실 정보와 달라 반영할 수 없습니다.",
}


def _sync_failed():
    return AdminAppException(
        code="TEACHER_APP_SYNC_FAILED", message=TEACHER_APP_SYNC_MESSAGE,
        status_code=502, retryable=True,
    )


def project_teacher_membership(
    teacher_id: str, *, school_id: str, school_name: str, joined_at: str, revision: int,
) -> dict:
    """Copy a confirmed registry membership into the teacher service."""
    if settings.app_env != "production":
        # Same split as get_teacher_record: local/test runs have no teacher service.
        return {"teacher_id": teacher_id, "school_id": school_id, "school_name": school_name,
                "state": "active", "updated": False}

    if not settings.teacher_directory_url or not settings.teacher_directory_service_account_email:
        raise _sync_failed()

    try:
        from google.auth.transport.requests import Request as GoogleRequest
        from google.oauth2 import id_token

        bearer = id_token.fetch_id_token(GoogleRequest(), settings.teacher_directory_url)
        endpoint = (settings.teacher_directory_url + "/api/internal/admin/teachers/"
                    + quote(teacher_id, safe="") + "/membership")
        body = json.dumps({
            "school_id": school_id, "school_name": school_name,
            "joined_at": joined_at, "revision": revision,
        }).encode("utf-8")
        request = Request(endpoint, data=body, method="POST", headers={
            "Authorization": "Bearer " + bearer,
            "Accept": "application/json",
            "Content-Type": "application/json",
        })
        with urlopen(request, timeout=10) as response:
            data = json.loads(response.read(16 * 1024).decode("utf-8"))
    except HTTPError as error:
        if error.code == 409:
            try:
                payload = json.loads(error.read(16 * 1024))
            except Exception:
                payload = {}
            code = payload.get("code") if isinstance(payload, dict) else None
            if code in _PROJECTION_CONFLICTS:
                raise AdminAppException(
                    code=code, message=_PROJECTION_CONFLICTS[code],
                    status_code=409, retryable=False,
                ) from None
        raise _sync_failed() from None
    except Exception:
        # Do not expose tokens, account IDs, or upstream response bodies.
        raise _sync_failed() from None

    if (not isinstance(data, dict) or data.get("teacher_id") != teacher_id
            or data.get("school_id") != school_id or data.get("state") != "active"):
        raise _sync_failed()
    return {"teacher_id": teacher_id, "school_id": school_id,
            "school_name": school_name, "state": "active",
            "updated": bool(data.get("updated"))}
