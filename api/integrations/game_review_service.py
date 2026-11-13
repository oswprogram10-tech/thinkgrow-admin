"""Server-to-server bridge to the classroom service's game-submission review.

The classroom (teacher) service owns game submissions, their packages and the
marketplace. Platform administrators review them from this site: this module calls
``POST /api/internal/admin/game-reviews`` with the admin API's Cloud Run identity and
the reviewing administrator's UID. Only allowlisted fields come back to the browser.
"""
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from api.config import settings
from api.models.errors import AdminAppException

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
STATUSES = ("pending_review", "approved", "rejected")
ROW_FIELDS = ("id", "title", "version", "category", "description", "status", "visibility",
              "created_at", "updated_at", "reviewed_at", "rejection_reason", "revoked_at",
              "revoke_reason", "package_hash", "package_bytes", "unpacked_bytes", "file_count",
              "entry_file", "signature_status", "local_compat", "marketplace_shared",
              "marketplace_share_id", "can_review")
PACKAGE_FIELDS = ("manifest", "files", "files_truncated", "entry_preview",
                  "entry_preview_truncated", "verification", "terms_version")
# Errors the classroom service may return that are safe to show to an operator.
ALLOWED_ERRORS = {
    "SUBMISSION_NOT_FOUND": "게임 제출물을 찾을 수 없습니다.",
    "SUBMISSION_NOT_PENDING": "검토 대기 중인 제출물이 아닙니다. 목록을 새로 고쳐 주세요.",
    "SUBMISSION_NOT_APPROVED": "승인된 제출물만 승인 철회할 수 있습니다.",
    "SUBMISSION_SELF_REVIEW_DENIED": "본인이 제출한 게임은 검토할 수 없습니다.",
    "SUBMISSION_REASON_REQUIRED": "사유를 입력해 주세요.",
    "SUBMISSION_PACKAGE_TAMPERED": "제출 패키지가 제출 당시와 달라 승인할 수 없습니다.",
    "MAINTENANCE_READ_ONLY": "교사 서비스 점검 중에는 검토 결과를 저장할 수 없습니다.",
    "MARKET_CERT_KEY_MISCONFIGURED": "마켓 승인 증명서 서명 키 설정을 확인해 주세요.",
}


def _unavailable():
    return AdminAppException("GAME_REVIEW_SERVICE_UNAVAILABLE",
                             "게임 검토 서비스에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.",
                             503, retryable=True)


def _clean_row(row, *, detail=False):
    if not isinstance(row, dict) or not SAFE_ID.fullmatch(str(row.get("id", ""))):
        raise ValueError("invalid submission row")
    clean = {key: row.get(key) for key in ROW_FIELDS}
    if detail:
        package = row.get("package")
        if not isinstance(package, dict):
            raise ValueError("invalid package detail")
        clean["package"] = {key: package.get(key) for key in PACKAGE_FIELDS}
    return clean


def _call(payload):
    base = settings.teacher_directory_url
    if not base:
        raise _unavailable()
    parsed = urlparse(base)
    if settings.app_env == "production":
        if parsed.scheme != "https" or not settings.teacher_directory_service_account_email:
            raise _unavailable()
        try:
            from google.auth.transport.requests import Request as GoogleRequest
            from google.oauth2 import id_token
            token = id_token.fetch_id_token(GoogleRequest(), base)
        except Exception:
            raise _unavailable() from None
    else:
        if parsed.scheme != "http" or parsed.hostname not in ("127.0.0.1", "localhost"):
            raise _unavailable()
        token = None
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(base + "/api/internal/admin/game-reviews",
                      data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read(2 * 1024 * 1024))
    except HTTPError as error:
        try:
            body = json.loads(error.read(16 * 1024))
        except (ValueError, TypeError):
            body = {}
        code = body.get("code") if isinstance(body, dict) else None
        if code in ALLOWED_ERRORS:
            raise AdminAppException(code, ALLOWED_ERRORS[code], error.code) from None
        raise _unavailable() from None
    except (URLError, TimeoutError, ValueError, TypeError):
        raise _unavailable() from None


def game_review_request(action, admin_uid, *, submission_id=None, status=None, reason=None):
    if action not in ("list", "get", "approve", "reject", "revoke"):
        raise ValueError("unknown review action")
    payload = {"action": action, "admin_uid": admin_uid}
    if action == "list":
        payload["status"] = status if status in STATUSES else "pending_review"
    else:
        if not isinstance(submission_id, str) or not SAFE_ID.fullmatch(submission_id):
            raise AdminAppException("SUBMISSION_NOT_FOUND", ALLOWED_ERRORS["SUBMISSION_NOT_FOUND"], 404)
        payload["submission_id"] = submission_id
    if action in ("reject", "revoke"):
        payload["reason"] = reason or ""
    data = _call(payload)
    try:
        if action == "list":
            rows = data.get("submissions") if isinstance(data, dict) else None
            if not isinstance(rows, list) or len(rows) > 100:
                raise ValueError("invalid submission list")
            return {"status": payload["status"], "submissions": [_clean_row(row) for row in rows]}
        return {"submission": _clean_row(data, detail=True)}
    except (ValueError, TypeError, AttributeError):
        raise _unavailable() from None
