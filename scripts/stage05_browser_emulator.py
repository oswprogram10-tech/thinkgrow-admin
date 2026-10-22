"""Run Stage 5 browser acceptance against isolated Firebase demo emulators only."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid

import requests


ADMIN_ROOT = Path(__file__).resolve().parents[1]
CODEX_ROOT = ADMIN_ROOT.parent
PLATFORM_ROOT = CODEX_ROOT / "thinkgrow-platform-integration"
PROJECT = "demo-thinkgrow-admin"
AUTH_HOST = "127.0.0.1:9099"
FIRESTORE_HOST = "127.0.0.1:8080"
AUTH_URL = "http://127.0.0.1:9099"
FIRESTORE_URL = "http://127.0.0.1:8080"
FIREBASE_TOOLS_ROOT = Path(r"C:\Users\oswtv\AppData\Roaming\npm\node_modules\firebase-tools")
NODE_MODULES = Path(
    os.environ.get(
        "CODEX_NODE_MODULES",
        r"C:\Users\oswtv\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\node_modules",
    )
)
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
RUNNER_STAGE = "startup"
RUNNER_DETAIL = ""
EMULATOR_DIAGNOSTICS: list[str] = []
EMULATOR_LOG_READER: threading.Thread | None = None
SERVER_DIAGNOSTICS: dict[str, list[str]] = {}
SERVER_LOG_READERS: dict[str, threading.Thread] = {}


def require_demo_environment() -> None:
    if not PLATFORM_ROOT.is_dir():
        raise RuntimeError("The separate teacher platform repository is unavailable")
    if not PROJECT.startswith("demo-"):
        raise RuntimeError("Refusing to run Stage 5 against a non-demo Firebase project")
    if not (FIREBASE_TOOLS_ROOT / "lib" / "emulator" / "auth" / "index.js").is_file():
        raise RuntimeError("Bundled local Auth emulator implementation is unavailable")
    firestore_jar = Path.home() / ".cache" / "firebase" / "emulators" / "cloud-firestore-emulator-v1.22.0.jar"
    if not firestore_jar.is_file():
        raise RuntimeError("Cached local Firestore emulator is unavailable; no download will be attempted")
    for port in (9099, 8080, 9150):
        require_free_port(port)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def require_free_port(port: int) -> None:
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise RuntimeError(f"Required local test port {port} is already in use; no process was stopped") from exc


def wait_ready(url: str, process: subprocess.Popen, label: str, timeout: float = 45) -> None:
    global RUNNER_DETAIL
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            if label == "demo Auth emulator" and EMULATOR_LOG_READER:
                EMULATOR_LOG_READER.join(timeout=2)
                RUNNER_DETAIL = f" Firebase helper exit={process.returncode}."
            if label == "demo Auth emulator" and EMULATOR_DIAGNOSTICS:
                RUNNER_DETAIL += " Firebase startup: " + " | ".join(EMULATOR_DIAGNOSTICS[-8:])
            service_name = {
                "administrator API": "admin_api",
                "administrator web app": "vite",
                "teacher web app": "teacher_api",
            }.get(label)
            if service_name:
                reader = SERVER_LOG_READERS.get(service_name)
                if reader:
                    reader.join(timeout=2)
                lines = SERVER_DIAGNOSTICS.get(service_name, [])
                RUNNER_DETAIL = f" {label} process exit={process.returncode}."
                if lines:
                    RUNNER_DETAIL += " Startup output: " + " | ".join(lines[-8:])
            raise RuntimeError(f"Local {label} exited before it became ready")
        try:
            response = requests.get(url, timeout=1)
            if response.status_code < 500:
                return
        except requests.RequestException:
            pass
        time.sleep(0.25)
    if label == "demo Auth emulator" and EMULATOR_DIAGNOSTICS:
        RUNNER_DETAIL = " Firebase startup: " + " | ".join(EMULATOR_DIAGNOSTICS[-8:])
    raise RuntimeError(f"Local {label} did not become ready in time")


def start_logged_server(name: str, command: list[str], **kwargs) -> subprocess.Popen:
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", bufsize=1, **kwargs,
    )
    SERVER_DIAGNOSTICS[name] = []

    def drain() -> None:
        if process.stdout is None:
            return
        for raw_line in process.stdout:
            line = raw_line.strip()
            if line:
                SERVER_DIAGNOSTICS[name].append(line[:240])

    reader = threading.Thread(target=drain, daemon=True)
    SERVER_LOG_READERS[name] = reader
    reader.start()
    return process


def stop_process(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        # Only the exact subprocess started by this runner is terminated.
        process.kill()
        process.wait(timeout=5)


def stop_emulators(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    try:
        if process.stdin:
            process.stdin.write("stop\n")
            process.stdin.flush()
        process.wait(timeout=15)
    except (BrokenPipeError, OSError, subprocess.TimeoutExpired):
        stop_process(process)


def browser_runtime() -> tuple[str, str]:
    node = shutil.which("node")
    if not node:
        candidate = NODE_MODULES.parent / "node.exe"
        if candidate.is_file():
            node = str(candidate)
    playwright_package = NODE_MODULES / "playwright" / "package.json"
    if not node or not playwright_package.is_file() or not CHROME.is_file():
        raise RuntimeError("Local Node, Playwright, or Chrome runtime is unavailable; no dependency was installed")
    return node, str(CHROME)


def java_21_runtime() -> Path:
    configured_home = os.environ.get("JAVA_HOME", "").strip()
    if configured_home:
        home = Path(configured_home)
        candidates = [home / "bin" / "java.exe", home / "bin" / "java"]
    else:
        resolved = shutil.which("java")
        candidates = [Path(resolved)] if resolved else []
    for executable in candidates:
        if not executable.is_file():
            continue
        try:
            result = subprocess.run(
                [str(executable), "-version"], capture_output=True, text=True,
                timeout=8, check=False,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError("The selected Java launcher did not respond; set JAVA_HOME to a JDK 21+ folder")
        version_text = result.stdout + result.stderr
        match = re.search(r'(?:openjdk|java) version "(\d+)(?:\.(\d+))?', version_text, re.IGNORECASE)
        if not match:
            continue
        major = int(match.group(1))
        if major == 1 and match.group(2):
            major = int(match.group(2))
        if major < 21:
            raise RuntimeError(f"Firestore emulator requires Java 21 or newer; selected Java is {major}. Set JAVA_HOME to a JDK 21+ folder")
        if result.returncode != 0:
            raise RuntimeError("The selected Java runtime failed its version check; set JAVA_HOME to a working JDK 21+ folder")
        return executable
    raise RuntimeError("Java 21+ was not found. Install a JDK 21+ and set JAVA_HOME to its installation folder")


def seed_demo_admin(db, admin_uid: str, email: str) -> None:
    from datetime import datetime, timezone

    db.collection("adminUsers").document(admin_uid).set({
        "schema_version": 1,
        "uid": admin_uid,
        "email": email,
        "active": True,
        "permissions": [
            "schools.read", "schools.write", "invites.issue", "invites.revoke",
            "join_requests.read", "join_requests.decide", "audit.read",
        ],
        "revision": 1,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    })


def create_demo_auth_user(email: str, password: str) -> tuple[str, str]:
    response = requests.post(
        f"{AUTH_URL}/identitytoolkit.googleapis.com/v1/accounts:signUp?key=demo-key",
        json={"email": email, "password": password, "returnSecureToken": True}, timeout=10,
    )
    response.raise_for_status()
    body = response.json()
    return body["localId"], body["idToken"]


def delete_new_docs(db, collection: str, before: set[str]) -> None:
    for snapshot in db.collection(collection).stream():
        if snapshot.id not in before:
            snapshot.reference.delete()


def cleanup_synthetic(admin_db, teacher_db, auth_app, admin_uid: str | None, admin_auth: str | None,
                      email: str, school_name: str, baseline_admin: dict[str, set[str]],
                      baseline_teacher: dict[str, set[str]]) -> None:
    from firebase_admin import auth

    school_ids = []
    for snap in admin_db.collection("schools").where("name", "==", school_name).stream():
        school_ids.append(snap.id)

    request_snaps = list(admin_db.collection("teacherJoinRequests").where("email", "==", email).stream())
    request_ids = [snap.id for snap in request_snaps]
    teacher_ids = set()
    teacher_uids = set()
    for snap in request_snaps:
        data = snap.to_dict() or {}
        if data.get("teacher_id"):
            teacher_ids.add(data["teacher_id"])
    for snap in teacher_db.collection("teachers").where("email", "==", email).stream():
        teacher_ids.add(snap.id)
        uid = (snap.to_dict() or {}).get("uid")
        if uid:
            teacher_uids.add(uid)
    try:
        teacher_uids.add(auth.get_user_by_email(email, app=auth_app).uid)
    except Exception:
        pass

    for teacher_id in teacher_ids:
        for snap in teacher_db.collection("classes").where("owner_id", "==", teacher_id).stream():
            class_id = snap.id
            for audit in teacher_db.collection("auditLogs").where("target_id", "==", class_id).stream():
                audit.reference.delete()
            snap.reference.delete()
        for collection in ("teachers", "schoolMemberships", "teacherSetups", "teacherPolicies", "teacherAIAccounts"):
            teacher_db.collection(collection).document(teacher_id).delete()
        for audit in teacher_db.collection("auditLogs").where("actor_id", "==", teacher_id).stream():
            audit.reference.delete()
    for uid in teacher_uids:
        for collection in ("uidMappings", "teacherRecovery"):
            teacher_db.collection(collection).document(uid).delete()
        try:
            auth.delete_user(uid, app=auth_app)
        except Exception:
            pass

    email_hash = hashlib.sha256(email.strip().casefold().encode("utf-8")).hexdigest()
    admin_db.collection("teacherJoinRequestEmailIndex").document(email_hash).delete()
    teacher_db.collection("teacherEmails").document(email_hash).delete()
    for request_id in request_ids:
        request_data = next((s.to_dict() or {} for s in request_snaps if s.id == request_id), {})
        revision = request_data.get("approval_revision", 1)
        job_id = "signup_" + hashlib.sha256(f"{request_id}:{revision}".encode()).hexdigest()[:40]
        admin_db.collection("schoolSignupRequests").document(job_id).delete()
        admin_db.collection("teacherJoinRequests").document(request_id).delete()
        for collection in ("adminAuditLogs", "adminOperationRequests"):
            for snap in admin_db.collection(collection).where("result_id", "==", request_id).stream():
                snap.reference.delete()
        for snap in admin_db.collection("adminAuditLogs").where("target_id", "==", request_id).stream():
            snap.reference.delete()
    for school_id in school_ids:
        for snap in admin_db.collection("schoolInvites").where("school_id", "==", school_id).stream():
            invite_id = snap.id
            for audit in admin_db.collection("adminAuditLogs").where("target_id", "==", invite_id).stream():
                audit.reference.delete()
            snap.reference.delete()
        for audit in admin_db.collection("adminAuditLogs").where("target_id", "==", school_id).stream():
            audit.reference.delete()
        admin_db.collection("schools").document(school_id).delete()
        teacher_db.collection("schools").document(school_id).delete()

    for uid in (admin_uid,):
        if uid:
            admin_db.collection("adminUsers").document(uid).delete()
            for snap in admin_db.collection("adminSessions").where("uid", "==", uid).stream():
                snap.reference.delete()
    for collection, ids in baseline_admin.items():
        delete_new_docs(admin_db, collection, ids)
    for collection, ids in baseline_teacher.items():
        delete_new_docs(teacher_db, collection, ids)

    if admin_auth:
        try:
            auth.delete_user(admin_uid, app=auth_app)
        except Exception:
            pass


def main() -> int:
    global RUNNER_STAGE, RUNNER_DETAIL, EMULATOR_LOG_READER
    RUNNER_STAGE = "demo prerequisites"
    require_demo_environment()
    RUNNER_STAGE = "local browser runtime"
    node, chrome = browser_runtime()
    RUNNER_STAGE = "Java 21 prerequisite"
    java_executable = java_21_runtime()
    for port in (5173, 8000):
        require_free_port(port)

    admin_email = f"stage5-admin-{uuid.uuid4().hex[:12]}@example.invalid"
    admin_password = f"Synthetic-{uuid.uuid4().hex}-aA1!"
    teacher_email = f"stage5-teacher-{uuid.uuid4().hex[:12]}@example.invalid"
    teacher_name = "합성 통합시험 교사"
    school_name = f"합성 브라우저시험학교-{uuid.uuid4().hex[:8]}"

    from firebase_admin import credentials, firestore
    from google.auth.credentials import AnonymousCredentials
    import firebase_admin

    class EmulatorCredential(credentials.Base):
        def get_credential(self):
            return AnonymousCredentials()

    previous_auth_emulator = os.environ.get("FIREBASE_AUTH_EMULATOR_HOST")
    previous_firestore_emulator = os.environ.get("FIRESTORE_EMULATOR_HOST")
    # The Admin SDKs used by this runner must be pinned to the demo emulators;
    # never let a test query fall through to a real Firebase project.
    os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = AUTH_HOST
    os.environ["FIRESTORE_EMULATOR_HOST"] = FIRESTORE_HOST
    auth_app = firebase_admin.initialize_app(
        EmulatorCredential(), options={"projectId": PROJECT}, name="stage05-browser-runner")
    teacher_db = firestore.Client(project=PROJECT, credentials=AnonymousCredentials())
    admin_db = firestore.Client(project=PROJECT, credentials=AnonymousCredentials(),
                                database="thinkgrow-school-registry")
    baseline_admin: dict[str, set[str]] = {}
    baseline_teacher: dict[str, set[str]] = {}
    emulators_ready = False

    admin_uid = None
    admin_id_token = None
    emulator_process = admin_api = vite = teacher_api = None
    preview_dir = admin_build_dir = None
    try:
        RUNNER_STAGE = "start demo emulators"
        emulator_env = os.environ.copy()
        emulator_env["STAGE05_FIREBASE_TOOLS_ROOT"] = str(FIREBASE_TOOLS_ROOT)
        # Use the verified runtime explicitly, ahead of Windows Java shims.
        emulator_env["PATH"] = str(java_executable.parent) + os.pathsep + emulator_env.get("PATH", "")
        emulator_process = subprocess.Popen(
            [node, str(ADMIN_ROOT / "scripts" / "stage05_start_emulators.js")],
            cwd=ADMIN_ROOT, env=emulator_env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", bufsize=1,
        )
        def capture_emulator_diagnostics() -> None:
            if not emulator_process or not emulator_process.stdout:
                return
            for raw_line in emulator_process.stdout:
                line = raw_line.strip()
                lowered = line.lower()
                if line and any(marker in lowered for marker in (
                    "fatal error", "java", "firestore emulator", "could not spawn",
                    "address already in use", "exited with code", "error:",
                )):
                    EMULATOR_DIAGNOSTICS.append(line[:240])
        EMULATOR_LOG_READER = threading.Thread(target=capture_emulator_diagnostics, daemon=True)
        EMULATOR_LOG_READER.start()
        RUNNER_STAGE = "wait for local Auth emulator"
        wait_ready(AUTH_URL, emulator_process, "demo Auth emulator")
        RUNNER_STAGE = "wait for local Firestore emulator"
        wait_ready(FIRESTORE_URL, emulator_process, "demo Firestore emulator")
        emulators_ready = True
        RUNNER_STAGE = "emulator baseline"
        baseline_admin = {
            name: {doc.id for doc in admin_db.collection(name).stream()}
            for name in ("adminOperationRequests",)
        }
        baseline_teacher = {
            name: {doc.id for doc in teacher_db.collection(name).stream()}
            for name in ("publicSignupRateLimits",)
        }

        RUNNER_STAGE = "synthetic administrator seed"
        admin_uid, admin_id_token = create_demo_auth_user(admin_email, admin_password)
        seed_demo_admin(admin_db, admin_uid, admin_email)

        RUNNER_STAGE = "temporary teacher Hosting build"
        dist_root = PLATFORM_ROOT / "dist"
        dist_root.mkdir(exist_ok=True)
        preview_dir = Path(tempfile.mkdtemp(prefix="stage05-browser-", dir=dist_root))
        build = subprocess.run(
            [sys.executable, "-B", str(PLATFORM_ROOT / "scripts" / "firebase_prepare.py"),
             "--output", str(preview_dir)],
            cwd=PLATFORM_ROOT, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=180,
        )
        if build.returncode:
            raise RuntimeError(f"Temporary teacher Hosting preview build failed (exit {build.returncode})")

        RUNNER_STAGE = "temporary administrator build"
        admin_build_dir = Path(tempfile.mkdtemp(prefix="stage05-admin-build-", dir=ADMIN_ROOT / "web"))
        web_root = ADMIN_ROOT / "web"
        typecheck = subprocess.run(
            [node, str(web_root / "node_modules" / "typescript" / "bin" / "tsc"),
             "--noEmit", "-p", str(web_root / "tsconfig.json")],
            cwd=web_root, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=120,
        )
        if typecheck.returncode:
            raise RuntimeError(f"Administrator TypeScript check failed (exit {typecheck.returncode})")
        admin_build = subprocess.run(
            [node, str(web_root / "node_modules" / "vite" / "bin" / "vite.js"), "build",
             "--outDir", str(admin_build_dir), "--emptyOutDir"],
            cwd=web_root, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=120,
        )
        if admin_build.returncode:
            raise RuntimeError(f"Temporary administrator web build failed (exit {admin_build.returncode})")

        admin_env = os.environ.copy()
        admin_env.update({
            "APP_ENV": "test", "FIREBASE_PROJECT_ID": PROJECT,
            "FIRESTORE_DATABASE_ID": "thinkgrow-school-registry",
            "FIREBASE_AUTH_EMULATOR_HOST": AUTH_HOST,
            "FIRESTORE_EMULATOR_HOST": FIRESTORE_HOST,
            "ALLOWED_ORIGINS": "http://127.0.0.1:5173",
            "COOKIE_SECURE": "false",
            "VITE_APP_ENV": "test", "VITE_FIREBASE_PROJECT_ID": PROJECT,
            "VITE_FIREBASE_AUTH_EMULATOR_URL": f"http://{AUTH_HOST}",
            "VITE_FIREBASE_API_KEY": "demo-key",
            "NODE_PATH": str(NODE_MODULES),
        })
        vite_bin = ADMIN_ROOT / "web" / "node_modules" / "vite" / "bin" / "vite.js"
        if not vite_bin.is_file():
            raise RuntimeError("Admin Vite runtime is unavailable")
        admin_python = ADMIN_ROOT / ".venv" / "Scripts" / "python.exe"
        if not admin_python.is_file():
            raise RuntimeError("Administrator project virtual-environment Python is unavailable")
        RUNNER_STAGE = "start local administrator API and UI"
        admin_api = subprocess.Popen(
            [str(admin_python), "-B", "-m", "uvicorn", "api.app:app", "--host", "127.0.0.1",
             "--port", "8000", "--no-access-log"], cwd=ADMIN_ROOT,
            env=admin_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", bufsize=1,
        )
        SERVER_DIAGNOSTICS["admin_api"] = []
        def drain_admin_api() -> None:
            if admin_api and admin_api.stdout:
                for raw_line in admin_api.stdout:
                    line = raw_line.strip()
                    if line:
                        SERVER_DIAGNOSTICS["admin_api"].append(line[:240])
        SERVER_LOG_READERS["admin_api"] = threading.Thread(target=drain_admin_api, daemon=True)
        SERVER_LOG_READERS["admin_api"].start()
        vite = subprocess.Popen(
            [node, str(vite_bin), "--host", "127.0.0.1", "--strictPort"],
            cwd=ADMIN_ROOT / "web", env=admin_env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", bufsize=1,
        )
        SERVER_DIAGNOSTICS["vite"] = []
        def drain_vite() -> None:
            if vite and vite.stdout:
                for raw_line in vite.stdout:
                    line = raw_line.strip()
                    if line:
                        SERVER_DIAGNOSTICS["vite"].append(line[:240])
        SERVER_LOG_READERS["vite"] = threading.Thread(target=drain_vite, daemon=True)
        SERVER_LOG_READERS["vite"].start()

        RUNNER_STAGE = "start local teacher API and Hosting preview"
        teacher_port = free_port()
        teacher_env = os.environ.copy()
        teacher_env.update({
            "THINKGROW_ENV": "emulator", "GCLOUD_PROJECT": PROJECT,
            "PORT": str(teacher_port), "THINKGROW_PUBLIC_ORIGIN": f"http://127.0.0.1:{teacher_port}",
            "THINKGROW_ADMIN_API_URL": "http://127.0.0.1:8000",
            "FIREBASE_AUTH_EMULATOR_HOST": AUTH_HOST,
            "FIRESTORE_EMULATOR_HOST": FIRESTORE_HOST,
            "THINKGROW_TEACHER_SIGNUP_MODE": "school_approval",
        })
        teacher_env["PYTHONPATH"] = str(PLATFORM_ROOT) + os.pathsep + teacher_env.get("PYTHONPATH", "")
        teacher_api = subprocess.Popen(
            [sys.executable, "-B", "-m", "cloud.api_server", "--static-root",
             str(preview_dir / "hosting")], cwd=PLATFORM_ROOT, env=teacher_env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", bufsize=1,
        )
        SERVER_DIAGNOSTICS["teacher_api"] = []
        def drain_teacher_api() -> None:
            if teacher_api and teacher_api.stdout:
                for raw_line in teacher_api.stdout:
                    line = raw_line.strip()
                    if line:
                        SERVER_DIAGNOSTICS["teacher_api"].append(line[:240])
        SERVER_LOG_READERS["teacher_api"] = threading.Thread(target=drain_teacher_api, daemon=True)
        SERVER_LOG_READERS["teacher_api"].start()
        wait_ready("http://127.0.0.1:8000/health", admin_api, "administrator API")
        wait_ready("http://127.0.0.1:5173", vite, "administrator web app")
        wait_ready(f"http://127.0.0.1:{teacher_port}/교사용_프로그램/essay.html",
                   teacher_api, "teacher web app")

        RUNNER_STAGE = "cross-application browser flow"
        test_env = os.environ.copy()
        test_env.update({
            "NODE_PATH": str(NODE_MODULES), "STAGE05_CHROME_PATH": chrome,
            "STAGE05_ADMIN_URL": "http://127.0.0.1:5173",
            "STAGE05_TEACHER_URL": f"http://127.0.0.1:{teacher_port}/교사용_프로그램/essay.html",
            "STAGE05_ADMIN_EMAIL": admin_email, "STAGE05_ADMIN_PASSWORD": admin_password,
            "STAGE05_TEACHER_EMAIL": teacher_email, "STAGE05_TEACHER_NAME": teacher_name,
            "STAGE05_SCHOOL_NAME": school_name,
        })
        result = subprocess.run(
            [node, str(ADMIN_ROOT / "tests" / "run_stage05_browser.js")],
            cwd=ADMIN_ROOT, env=test_env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=240,
        )
        lines = [line for line in result.stdout.splitlines() if line.startswith("STAGE05_RESULT=")]
        summary = json.loads(lines[-1].split("=", 1)[1]) if lines else {"ok": False, "stage": "runner"}
        if not summary.get("ok") or result.returncode:
            stage = summary.get("stage", "unknown")
            error_type = summary.get("error_type", "browser test did not finish")
            diagnostic = summary.get("diagnostic")
            RUNNER_DETAIL = f" Browser substage={stage}; error={error_type}."
            if isinstance(diagnostic, dict):
                RUNNER_DETAIL += " Registration response=" + json.dumps(diagnostic, ensure_ascii=True)
            elif isinstance(summary.get("mismatch_guard"), dict):
                RUNNER_DETAIL += " Email-mismatch guard=" + json.dumps(summary["mismatch_guard"], ensure_ascii=True)
            raise RuntimeError(f"Stage 5 browser flow failed at {stage} ({error_type})")

        RUNNER_STAGE = "verify synthetic Firestore records"
        school_id = summary.get("school_id")
        request_id = summary.get("request_id")
        class_id = summary.get("class_id")
        if not (school_id and request_id and class_id):
            raise RuntimeError("Browser flow returned an incomplete non-secret acceptance summary")
        school_doc = admin_db.collection("schools").document(school_id).get().to_dict() or {}
        request_doc = admin_db.collection("teacherJoinRequests").document(request_id).get().to_dict() or {}
        class_doc = teacher_db.collection("classes").document(class_id).get().to_dict() or {}
        completed_teacher_id = request_doc.get("completed_teacher_id")
        if school_doc.get("name") != school_name or request_doc.get("status") != "completed":
            RUNNER_DETAIL = " Synthetic verification: school/request completion state mismatch."
            raise RuntimeError("Firestore acceptance records did not reach the expected demo-only state")
        if class_doc.get("school_id") != school_id or class_doc.get("owner_id") != completed_teacher_id:
            RUNNER_DETAIL = (
                " Synthetic verification: class school/owner linkage mismatch; "
                f"school_link={class_doc.get('school_id') == school_id}, "
                f"owner_link={class_doc.get('owner_id') == completed_teacher_id}."
            )
            raise RuntimeError("New class did not inherit the approved school and teacher ownership")
        directory_response = requests.get(
            f"http://127.0.0.1:{teacher_port}/api/internal/admin/teachers/{completed_teacher_id}", timeout=10)
        directory_data = directory_response.json()
        if (directory_response.status_code != 200 or directory_data.get("teacher_id") != completed_teacher_id
                or directory_data.get("active") is not True
                or set(directory_data) != {"teacher_id", "uid", "name", "email", "active"}):
            RUNNER_DETAIL = "Synthetic admin-directory lookup did not return the minimal active-teacher contract."
            raise RuntimeError("The separated admin API cannot resolve the approved teacher")
        local_registry_leak = (
            list(teacher_db.collection("schoolInvites").where("school_id", "==", school_id).limit(1).stream())
            or teacher_db.collection("teacherJoinRequests").document(request_id).get().exists
            or teacher_db.collection("teacherJoinRequestEmailIndex").document(
                hashlib.sha256(teacher_email.casefold().encode("utf-8")).hexdigest()).get().exists
            or list(teacher_db.collection("schoolSignupRequests").where(
                "join_request_id", "==", request_id).limit(1).stream())
        )
        if local_registry_leak:
            RUNNER_DETAIL = "Isolation failure: admin registry records appeared in the teacher default database."
            raise RuntimeError("School registry data leaked into the teacher default database")
        local_school = teacher_db.collection("schools").document(school_id).get().to_dict() or {}
        if local_school.get("name") != school_name or "invite_id" in local_school:
            RUNNER_DETAIL = "Teacher-side school projection is missing or contains registry-only fields."
            raise RuntimeError("Teacher-side school projection did not meet the minimal-data boundary")
        print(json.dumps({
            "ok": True,
            "scope": "demo Firebase Auth/Firestore emulators + local browser apps only",
            "flow": ["admin login", "school and invite", "teacher application", "admin approval",
                     "approved signup", "automatic teacher login", "first-run settings", "school-linked class"],
            "independent_local_builds": {
                "administrator": str(admin_build_dir),
                "teacher_hosting": str(preview_dir / "hosting"),
            },
            "temporary_teacher_hosting_files": json.loads(build.stdout)["files"],
            "school_id": school_id,
            "request_id": request_id,
            "class_id": class_id,
            "cleanup": "synthetic documents and identities removed before emulator shutdown",
        }, ensure_ascii=False))
        return 0
    finally:
        stop_process(teacher_api)
        stop_process(vite)
        stop_process(admin_api)
        try:
            if emulators_ready:
                cleanup_synthetic(admin_db, teacher_db, auth_app, admin_uid, admin_id_token,
                                  teacher_email, school_name, baseline_admin, baseline_teacher)
        finally:
            admin_db.close()
            teacher_db.close()
            firebase_admin.delete_app(auth_app)
            if previous_auth_emulator is None:
                os.environ.pop("FIREBASE_AUTH_EMULATOR_HOST", None)
            else:
                os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = previous_auth_emulator
            if previous_firestore_emulator is None:
                os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
            else:
                os.environ["FIRESTORE_EMULATOR_HOST"] = previous_firestore_emulator
            stop_emulators(emulator_process)
            if admin_build_dir and admin_build_dir.exists():
                resolved_admin_build = admin_build_dir.resolve()
                allowed_web_root = (ADMIN_ROOT / "web").resolve()
                if resolved_admin_build.parent == allowed_web_root and resolved_admin_build.name.startswith("stage05-admin-build-"):
                    shutil.rmtree(resolved_admin_build)
            if preview_dir and preview_dir.exists():
                resolved = preview_dir.resolve()
                allowed_parent = (PLATFORM_ROOT / "dist").resolve()
                if resolved.parent == allowed_parent and resolved.name.startswith("stage05-browser-"):
                    shutil.rmtree(resolved)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        # Error messages may include request data; emit the class only.
        if RUNNER_STAGE == "Java 21 prerequisite":
            RUNNER_DETAIL = " " + str(exc)
        elif RUNNER_STAGE == "emulator baseline":
            RUNNER_DETAIL = " Diagnostic: " + str(exc).replace("\n", " ")[:280]
        print(f"Stage 5 emulator browser run stopped safely at {RUNNER_STAGE} ({type(exc).__name__}).{RUNNER_DETAIL}", file=sys.stderr)
        raise SystemExit(1)
