import os
import re
from typing import List, Optional
from urllib.parse import urlparse
from dotenv import load_dotenv

# Load local .env if present
load_dotenv()

VALID_ENVIRONMENTS = ("development", "test", "production")

class Settings:
    def __init__(self, override_env: Optional[dict] = None):
        env = os.environ if override_env is None else override_env

        self.app_env: str = env.get("APP_ENV", "development").strip().lower()
        if self.app_env not in VALID_ENVIRONMENTS:
            raise ValueError(
                f"유효하지 않은 APP_ENV='{self.app_env}'입니다. "
                f"반드시 {VALID_ENVIRONMENTS} 중 하나여야 합니다."
            )

        self.host: str = env.get("HOST", "127.0.0.1").strip()
        self.port: int = int(env.get("PORT", "8000"))

        # Firebase Project Configuration
        self.firebase_project_id: str = env.get("FIREBASE_PROJECT_ID", "demo-thinkgrow-admin").strip()
        if not self.firebase_project_id:
            raise ValueError("FIREBASE_PROJECT_ID는 비어 있을 수 없습니다.")

        # Production must use the dedicated school registry database. Local
        # development and tests remain on the isolated emulator's default DB.
        self.firestore_database_id: str = env.get("FIRESTORE_DATABASE_ID", "(default)").strip()
        self.teacher_directory_url: str = env.get("TEACHER_DIRECTORY_URL", "").strip().rstrip("/")
        self.teacher_directory_service_account_email: str = env.get(
            "TEACHER_DIRECTORY_SERVICE_ACCOUNT_EMAIL", ""
        ).strip().lower()
        self.teacher_app_service_account_email: str = env.get(
            "TEACHER_APP_SERVICE_ACCOUNT_EMAIL", ""
        ).strip().lower()
        self.admin_service_audience: str = env.get("ADMIN_SERVICE_AUDIENCE", "").strip().rstrip("/")

        # Emulator hosts
        self.auth_emulator_host: str = env.get("FIREBASE_AUTH_EMULATOR_HOST", "").strip()
        self.firestore_emulator_host: str = env.get("FIRESTORE_EMULATOR_HOST", "").strip()

        # Origin & CORS
        origins_str = env.get("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").strip()
        self.allowed_origins: List[str] = [
            orig.strip().rstrip("/") for orig in origins_str.split(",") if orig.strip()
        ]

        # Cookie configuration (Hosting -> Cloud Run requires __session)
        self.cookie_name: str = "__session"
        cookie_secure_raw = env.get("COOKIE_SECURE")
        if cookie_secure_raw is not None:
            self.cookie_secure: bool = cookie_secure_raw.strip().lower() in ("true", "1", "yes")
        else:
            self.cookie_secure = (self.app_env == "production")

        self.cookie_same_site: str = "Strict"
        self.cookie_path: str = "/"
        self.cookie_domain: Optional[str] = None

        # A session ends after 15 minutes without any operator request, and in
        # any case 8 hours after login (an upper bound for a working day).
        self.session_max_age_seconds: int = int(env.get("SESSION_MAX_AGE_SECONDS", "28800"))
        self.session_idle_timeout_seconds: int = int(env.get("SESSION_IDLE_TIMEOUT_SECONDS", "900"))

        # Recent login maximum allowable age in seconds (Plan Section 7.1)
        self.recent_login_max_age_seconds: int = int(env.get("RECENT_LOGIN_MAX_AGE_SECONDS", "900")) # 15 minutes
        self.sensitive_action_max_age_seconds: int = int(env.get("SENSITIVE_ACTION_MAX_AGE_SECONDS", "900")) # 15 minutes

        # Stage 4 membership preview token secret. Production must inject a secret
        # from Secret Manager; only isolated development/test may use a stable fallback.
        self.membership_preview_secret: str = env.get("MEMBERSHIP_PREVIEW_SECRET", "").strip()
        if not self.membership_preview_secret:
            if self.app_env != "production":
                self.membership_preview_secret = f"thinkgrow-admin-membership-preview-salt-{self.firebase_project_id}"

        self._validate()

    def _validate(self) -> None:
        """Fail-closed environment isolation validation."""
        if self.app_env == "production":
            if self.firebase_project_id.startswith("demo-"):
                raise ValueError("운영 환경(production)에서는 demo- 프로젝트 ID를 사용할 수 없습니다.")

            if self.auth_emulator_host or self.firestore_emulator_host:
                raise ValueError("운영 환경(production)에서는 Firebase 에뮬레이터 설정을 활성화할 수 없습니다.")

            if self.firestore_database_id == "(default)":
                raise ValueError("운영 관리자 API는 FIRESTORE_DATABASE_ID에 전용 데이터베이스 ID를 지정해야 합니다.")
            if not re.fullmatch(r"[a-z][a-z0-9-]{2,62}", self.firestore_database_id):
                raise ValueError("FIRESTORE_DATABASE_ID는 소문자·숫자·하이픈으로 된 3~63자 ID여야 합니다.")

            if not self.teacher_directory_url or not self.teacher_directory_service_account_email:
                raise ValueError("운영 환경에서는 교사 디렉터리 API URL과 호출 서비스 계정을 설정해야 합니다.")
            directory_url = urlparse(self.teacher_directory_url)
            if (directory_url.scheme != "https" or not directory_url.hostname
                    or directory_url.username or directory_url.password
                    or directory_url.path not in ("", "/")
                    or directory_url.query or directory_url.fragment):
                raise ValueError("TEACHER_DIRECTORY_URL은 HTTPS 서비스 원본 주소여야 합니다.")
            if not re.fullmatch(r"[a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com",
                                self.teacher_directory_service_account_email):
                raise ValueError("TEACHER_DIRECTORY_SERVICE_ACCOUNT_EMAIL 형식이 올바르지 않습니다.")

            if not self.teacher_app_service_account_email or not self.admin_service_audience:
                raise ValueError("운영 환경에서는 교사 API 호출 서비스 계정과 관리자 API audience가 필요합니다.")
            if not re.fullmatch(r"[a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com",
                                self.teacher_app_service_account_email):
                raise ValueError("TEACHER_APP_SERVICE_ACCOUNT_EMAIL 형식이 올바르지 않습니다.")
            admin_audience = urlparse(self.admin_service_audience)
            if (admin_audience.scheme != "https" or not admin_audience.hostname
                    or admin_audience.username or admin_audience.password
                    or admin_audience.path not in ("", "/")
                    or admin_audience.query or admin_audience.fragment):
                raise ValueError("ADMIN_SERVICE_AUDIENCE는 HTTPS 서비스 원본 주소여야 합니다.")

            if not self.cookie_secure:
                raise ValueError("운영 환경(production)에서는 COOKIE_SECURE가 반드시 True여야 합니다.")

            if not self.allowed_origins:
                raise ValueError("운영 환경(production)에서는 ALLOWED_ORIGINS가 최소 1개 이상 지정되어야 합니다.")

            for orig in self.allowed_origins:
                parsed = urlparse(orig)
                host = parsed.hostname or ""
                if host in ("localhost", "127.0.0.1", "0.0.0.0") or host.endswith(".local"):
                    raise ValueError(f"운영 환경 ALLOWED_ORIGINS에 로컬 주소({orig})가 포함될 수 없습니다.")
                if parsed.scheme != "https":
                    raise ValueError(f"운영 환경 ALLOWED_ORIGINS는 반드시 HTTPS여야 합니다: {orig}")

            if not self.membership_preview_secret:
                raise ValueError("운영 환경에서는 Secret Manager로 MEMBERSHIP_PREVIEW_SECRET을 설정해야 합니다.")
            if len(self.membership_preview_secret.encode("utf-8")) < 32:
                raise ValueError("운영 환경 MEMBERSHIP_PREVIEW_SECRET은 UTF-8 기준 32바이트 이상이어야 합니다.")

        elif self.app_env in ("development", "test"):
            # Local dev and test environments must target isolated demo project
            if not self.firebase_project_id.startswith("demo-"):
                raise ValueError(
                    f"로컬 개발 및 시험 환경({self.app_env})에서는 실제 운영 프로젝트 연결을 방어하기 위해 "
                    f"FIREBASE_PROJECT_ID가 반드시 'demo-'로 시작해야 합니다: {self.firebase_project_id}"
                )

            # Check emulator hosts point to loopback
            for host_str in (self.auth_emulator_host, self.firestore_emulator_host):
                if host_str:
                    host = host_str.split(":")[0]
                    if host not in ("127.0.0.1", "localhost"):
                        raise ValueError(f"개발/시험 에뮬레이터 호스트는 loopback(127.0.0.1/localhost)이어야 합니다: {host_str}")

settings = Settings()
