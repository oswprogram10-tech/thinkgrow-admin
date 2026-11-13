"""Narrow server-to-server bridge to the classroom service's school-admin API."""
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from api.config import settings
from api.models.errors import AdminAppException


def _unavailable():
    return AdminAppException("SCHOOL_ADMIN_SERVICE_UNAVAILABLE",
                             "학교 관리자 계정 서비스에 연결할 수 없습니다.", 503, retryable=True)


def school_admin_request(payload):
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
    request = Request(base + "/api/internal/admin/school-admins",
                      data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=15) as response:
            data = json.loads(response.read(64 * 1024))
        if not isinstance(data, dict) or data.get("school_id") != payload.get("school_id"):
            raise ValueError("unexpected response")
        setup_url = data.get("setup_url")
        if setup_url is not None and (not isinstance(setup_url, str) or len(setup_url) > 4096
                                      or urlparse(setup_url).scheme != "https"):
            raise ValueError("invalid setup URL")
        action = payload.get("action")
        if action == "list":
            rows = data.get("admins")
            if not isinstance(rows, list) or len(rows) > 100 or not isinstance(data.get("has_more"), bool):
                raise ValueError("invalid administrator list")
            clean = []
            for row in rows:
                if (not isinstance(row, dict) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", str(row.get("admin_id", "")))
                        or not isinstance(row.get("name"), str) or len(row["name"]) > 80
                        or not isinstance(row.get("email"), str) or len(row["email"]) > 254
                        or row.get("state") not in ("active", "disabled")):
                    raise ValueError("invalid administrator")
                clean.append({key: row[key] for key in ("admin_id", "name", "email", "state")})
            return {"school_id": payload["school_id"], "admins": clean, "has_more": data["has_more"]}
        admin_id = data.get("admin_id")
        if not isinstance(admin_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", admin_id):
            raise ValueError("invalid administrator ID")
        if action == "deactivate":
            if admin_id != payload.get("admin_id") or data.get("state") != "disabled":
                raise ValueError("invalid deactivation response")
            return {"school_id": payload["school_id"], "admin_id": admin_id, "state": "disabled"}
        if action != "provision" or data.get("state") != "active":
            raise ValueError("invalid assignment response")
        status = data.get("setup_link_status")
        if status not in ("ready", "unavailable") or (status == "ready") != bool(setup_url):
            raise ValueError("invalid setup status")
        # Older classroom services do not report e-mail delivery: treat as not sent.
        email_status = data.get("setup_email_status")
        if email_status not in ("sent", "failed", "not_requested"):
            email_status = "not_requested"
        return {"school_id": payload["school_id"], "admin_id": admin_id, "state": "active",
                "setup_url": setup_url, "setup_link_status": status,
                "setup_email_status": email_status}
    except HTTPError as error:
        try:
            body = json.loads(error.read(16 * 1024))
        except (ValueError, TypeError):
            body = {}
        allowed = {
            "ACCOUNT_ROLE_CONFLICT": "이미 사용 중인 이메일입니다. 별도의 관리자 이메일을 사용해 주세요.",
            "SCHOOL_MEMBERSHIP_CONFLICT": "다른 학교에 연결된 관리자 계정입니다.",
            "SCHOOL_ADMIN_DISABLED": "해제된 관리자 계정입니다. 별도 계정을 지정해 주세요.",
            "SCHOOL_ADMIN_NOT_FOUND": "해당 학교의 관리자 계정을 찾을 수 없습니다.",
            "SCHOOL_NOT_FOUND": "학교 정보를 확인할 수 없습니다.",
        }
        code = body.get("code") if isinstance(body, dict) else None
        if code in allowed:
            raise AdminAppException(code, allowed[code], error.code) from None
        raise _unavailable() from None
    except (URLError, TimeoutError, ValueError, TypeError):
        raise _unavailable() from None
