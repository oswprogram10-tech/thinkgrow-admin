# 관리자 0~1단계 검수 결함 보완 보고서 (Stage 0~1 Review Fixes)

- 작성 일시: 2026-10-22
- 작성자: 생각쑥쑥 구현 에이전트
- 검수자: Codex
- 대상: `C:/Users/oswtv/Documents/Codex/thinkgrow-admin/`
- 참조 문서:
  1. 전체 계획서 v1.1 (`docs/implementation-plan-v1.1.md`)
  2. 0~1단계 구현 지시서 (`thinkgrow-admin-agent-prompts/00-01-setup-and-admin-auth.md`)
  3. 독립 검수 보고서 (`admin-stage01-review/review-2026-10-22.md`)
  4. 기존 인계 보고서 (`docs/handoffs/stage-01-report.md`)

---

## 1. 개요 및 요약

Codex의 0~1단계 독립 검수(`review-2026-10-22.md`)에서 발견된 결함(R01~R07)을 `thinkgrow-admin/` 내에서 수정·보완하였습니다.  
기존 원본(`졸업 작품 임시.01/`)과 연동 체크아웃(`thinkgrow-platform-integration/`)은 읽기 전용으로 보존되었으며 제품 소스 변경은 발생하지 않았습니다.

### 전체 시험 실행 요약
1. **단위 및 스키마 테스트**: **30 passed**, 1 skipped (에뮬레이터 비구동 시 안전 skip), 0 failed (1.97s, exit code 0)
2. **실제 demo 에뮬레이터 통합 테스트**: **31 passed**, 0 skipped, 0 failed (2.52s, exit code 0)
   - 새 프로세스 첫 로그인(cold start), 실제 demo Auth ID 토큰 검증, 세션 발급, 다중 탭 CSRF 일치, Auth 계정 중지(disabled=True) 시 즉각 차단, 로그아웃 후 세션 폐기 전 과정 통과.
3. **프런트엔드 UI 이스케이프 및 안전성 테스트**: **통과** (`npm test`, exit code 0)
4. **TypeScript / Vite 프로덕션 빌드**: **성공** (`npm run build`, exit code 0)

---

## 2. 결함별(R01~R07) 원인 분석 및 수정 내역

### R01: Firebase 초기화 및 demo 자격 증명 (Cold-Start Login & No ADC Fallback)
- **원인**:
  1. `POST /api/admin/session` 진입 시 `verify_firebase_id_token`이 먼저 호출되나, Firebase Admin 앱 초기화가 `firestore.py:get_firestore_db()` 호출 시점으로 지연되어 있어 새 프로세스에서 첫 로그인 시 `ValueError: The default Firebase app does not exist`로 401이 발생함.
  2. `firebase_admin.initialize_app(options={"projectId": ...})` 호출 시 명시적 자격 증명이 누락되어 `google.auth.default()`(ADC)를 탐색하다가 `DefaultCredentialsError` 발생.
  3. SDK 초기화/네트워크 오류가 사용자 입력 오류(401)로 오분류됨.
- **수정 내용**:
  1. 명시적이고 멱등적인 초기화 모듈 `api/firebase_init.py` 신설. FastAPI `lifespan` 시작점 및 `verify_firebase_id_token()`, `get_firestore_client()` 최상단에서 `ensure_firebase_initialized()` 보장.
  2. `demo-` 프로젝트 환경에서는 GCP ADC/메타데이터 서버를 일체 호출하지 않는 `AnonymousCredentials()` 기반 `EmulatorCredential`을 주입하여 자격 증명이 없는 로컬 환경에서도 실패 없이 동작하도록 격리.
  3. 인증 서비스 장애 및 SDK 통신 오류 시 사용자 비밀번호 오류(401)가 아닌 503 `SERVICE_UNAVAILABLE`을 반환하도록 구분.
- **회귀시험**:
  - `tests/test_emulator_integration.py::test_live_demo_emulator_full_lifecycle` (새 프로세스에서 사전 SDK 초기화나 모의 객체 주입 없이 실제 demo Auth 에뮬레이터 토큰으로 첫 로그인 성공 검증)
- **수정 파일**: `api/firebase_init.py` (신규), `api/repositories/firestore.py`, `api/auth/firebase_auth.py`, `api/app.py`.

---

### R02: 기존 세션의 Firebase 계정 중지·폐기 및 최근 로그인 (Live Account State & auth_time)
- **설계 선택과 이유**:
  - **자체 세션(`adminSessions`) 유지 + 매 요청 Firebase Auth 상태 실시간 대조**:
    Firebase Hosting 환경에서는 `__session` 쿠키만 백엔드로 전달되므로, 동일 프로젝트 내 교사/학생 계정 세션의 관리자 오용을 원천 차단하기 위해 `purpose: admin` 및 세션 해시 관리가 필수적입니다.
  - 여기에 매 요청마다 `auth.get_user(uid)` 상태를 확인하여 Firebase 계정 중지(`disabled=True`), 삭제, 토큰 폐기(`tokens_valid_after_timestamp`)를 즉시 반영하는 방식을 채택했습니다.
- **원인 및 수정 내용**:
  1. 기존 세션 검증이 `adminUsers.active`만 확인하고 Firebase Auth의 계정 비활성화 상태를 확인하지 않던 결함 수정:
     `dependencies.py:get_current_admin`에서 `get_firebase_user_record(uid)`를 호출하여 `disabled=True` 또는 삭제된 경우 403 `ADMIN_NOT_ACTIVE`로 즉시 차단.
  2. 토큰 폐기(`auth.revoke_refresh_tokens(uid)`) 반영:
     Firebase Auth의 `tokens_valid_after_timestamp`(밀리초 단위)를 초 단위로 정규화하여 세션에 보관된 `auth_time`과 비교. 세션 인증 시각 이후에 토큰이 폐기된 경우 해당 세션을 `revoked=True`로 마킹하고 401 `SESSION_REVOKED`로 차단.
  3. 최근 로그인 검증:
     `POST /api/admin/session`에서 ID 토큰의 `auth_time`을 검증. `now - auth_time > 900초(15분)` 초과 시 401 `UNAUTHENTICATED` ("최근 로그인 정보가 만료되었습니다")로 세션 발급 거부. 세션 문서에 `auth_time` 기록.
- **회귀시험**:
  - `tests/test_admin_auth_api.py::test_stale_auth_time_rejected`
  - `tests/test_admin_auth_api.py::test_future_auth_time_rejected`
  - `tests/test_admin_auth_api.py::test_firebase_disabled_user_blocks_existing_session`
  - `tests/test_admin_auth_api.py::test_firebase_token_revocation_blocks_existing_session`
  - `tests/test_emulator_integration.py::test_live_demo_emulator_full_lifecycle` (실제 Auth 에뮬레이터 `update_user(uid, disabled=True)` 후 기존 세션 403 차단 실동작 검증)
- **수정 파일**: `api/auth/dependencies.py`, `api/routes/auth_routes.py`, `api/auth/firebase_auth.py`, `api/repositories/admin_sessions.py`, `contracts/admin-sessions.schema.json`.

---

### R03: 여러 탭 CSRF 및 로그아웃 처리 (Multi-Tab Derived CSRF & Accurate Logout UI)
- **설계 선택과 이유 (파생 토큰 방식 / HMAC Derived CSRF)**:
  - `GET /api/admin/session` 호출 시마다 무작위 CSRF 토큰을 새로 발급하여 DB를 덮어쓰면, 탭 A가 열린 상태에서 탭 B가 새로고침/조회할 때 탭 A의 토큰이 즉시 무효화되는 문제가 발생합니다.
  - **해결책**: HttpOnly `__session` 쿠키에 보관된 비밀 세션 토큰으로부터 HMAC-SHA256(`derive_csrf_token(raw_session_token)`)을 통해 결정론적으로 파생되는 CSRF 토큰 방식을 구현했습니다.
  - 브라우저 쿠키는 HttpOnly이므로 공격자 Origin의 스크립트는 원본 세션 토큰을 읽을 수 없어 CSRF 토큰을 파생하거나 위조할 수 없습니다.
  - 동일한 세션 쿠키를 공유하는 모든 탭(탭 A, 탭 B)은 `GET /api/admin/session` 시 항상 일치하는 유효한 CSRF 토큰을 받으므로 탭 간 간섭 및 불필요한 무효화가 발생하지 않습니다.
- **로그아웃 UI 정정**:
  - `web/src/main.ts`에서 서버 로그아웃 호출이 실패(네트워크 오류, 500 등)했을 때 무조건 "정상적으로 로그아웃되었습니다"를 띄우던 문제를 수정.
  - 실패 시 에러 메시지를 표시하고 세션 상태를 유지하여 사용자가 재시도할 수 있도록 함.
  - 단, 세션이 이미 만료(401 `SESSION_EXPIRED`)되었거나 폐기(401 `SESSION_REVOKED`)된 상태에서의 로그아웃 요청은 클라이언트 상태를 정상 정리하고 안전하게 로그아웃 안내를 출력.
- **회귀시험**:
  - `tests/test_admin_auth_api.py::test_multi_tab_csrf_consistency`
  - `tests/test_emulator_integration.py::test_live_demo_emulator_full_lifecycle` (탭 A와 탭 B의 세션 조회 후 탭 A 토큰으로 정상 로그아웃 및 세션 폐기 검증)
- **수정 파일**: `api/auth/security.py`, `api/routes/auth_routes.py`, `api/auth/dependencies.py`, `web/src/main.ts`.

---

### R04: 설정의 fail-closed 분리 (Strict Environment Isolation)
- **원인 및 수정 내용**:
  1. `api/config.py`의 `Settings`에서 `APP_ENV=production`임에도 불구하고 `demo-` 프로젝트나 에뮬레이터 환경변수, localhost Origin, 비보안 쿠키가 함께 존재할 때 기동을 거절하지 않던 문제 수정.
  2. `Settings._validate()` 강화:
     - `production`: `demo-` 프로젝트명, 에뮬레이터 환경변수 존재, `COOKIE_SECURE=False`, `ALLOWED_ORIGINS` 내 localhost/127.0.0.1 또는 비-HTTPS 주소 포함 시 즉시 `ValueError` 발생.
     - `development` / `test`: 실제 운영 프로젝트 오접속을 방어하기 위해 `FIREBASE_PROJECT_ID`가 반드시 `demo-`로 시작해야 함을 강제. 에뮬레이터 호스트가 127.0.0.1/localhost가 아닌 경우 거절.
  3. 프런트엔드 환경 변수 분리:
     - `web/.env.example` 추가 및 `web/src/vite-env.d.ts` 타입 정의.
     - `web/src/auth.ts`: `VITE_APP_ENV=production` 빌드에서 `demo-` 프로젝트명 사용 시 에러 발생 및 에뮬레이터 연결 차단.
- **회귀시험**:
  - `tests/test_admin_auth_api.py::test_fail_closed_production_settings_rejects_emulators`
  - `tests/test_admin_auth_api.py::test_fail_closed_production_settings_rejects_demo_project`
  - `tests/test_admin_auth_api.py::test_fail_closed_development_settings_rejects_real_project`
- **수정 파일**: `api/config.py`, `web/.env.example`, `web/src/vite-env.d.ts`, `web/src/auth.ts`.

---

### R05: 비밀값이 없는 오류와 안전한 화면 출력 (Leak-Free Errors & Safe HTML Escaping)
- **원인 및 수정 내용**:
  1. `api/app.py`의 `RequestValidationError` 핸들러가 `exc.errors()` 전체를 반환하면서 Pydantic의 `input` 속성에 담긴 민감 입력값(합성 비밀번호, 토큰 표식 등)이 400 본문에 노출되던 결함 수정.
     - `input`과 `ctx`를 완전히 제거하고 허용된 위치(`field`), 에러 코드(`code`), 안전한 안내 문구(`message`)만 반환하도록 정제.
  2. `web/src/main.ts`의 XSS 방어:
     - 동적 문자열(이메일, UID, 권한 목록, 서버 에러 메시지, 환경명 등)을 `innerHTML`에 직접 삽입하던 부분을 `escapeHtml()` 함수를 통해 HTML 엔티티로 이스케이프하여 출력.
     - 악의적인 `<script>`, `<img>`, `<svg>` 태그 주입 시 실행되지 않고 순수 텍스트로 렌더링되도록 처리.
- **회귀시험**:
  - `tests/test_admin_auth_api.py::test_validation_error_does_not_leak_input_tokens` (민감 표식 `TG_SUPER_SECRET_VALUE_12345`가 오류 응답 본문 및 필드에 남지 않음을 검증)
  - `web/test-ui-escape.mjs` (악성 XSS 페이로드 이스케이프 검증 스크립트 실행, `npm test`)
- **수정 파일**: `api/app.py`, `web/src/main.ts`, `web/test-ui-escape.mjs` (신규), `web/package.json`.

---

### R06: 기존 정책을 보존하는 계약 정정 (Legacy Policy Alignment & State Consistency)
- **원인 및 수정 내용**:
  1. `contracts/teacher-signup-api-spec.json`:
     - 가입 완료(`POST /api/essay/register`) 비밀번호 최소 길이를 기존 8자에서 기존 소스(`cloud/identity.py:286`) 정책인 **최소 12자 이상(`minLength: 12`)**으로 정정.
     - 가입 성공 응답을 HTTP 200에서 기존 소스(`cloud/identity_routes.py:31`) 규격인 **HTTP 201 Created**로 정정하고, 기존 필수 필드인 `id`, `name`, `recovery_code`를 스키마에 명시.
  2. 상태 전이 문서와 스키마 간 불일치 해소:
     - `contracts/state-transitions.md`의 `teacherJoinRequests` 상태 다이어그램에서 스키마에 존재하지 않는 `failed` 전이 제거.
     - `failed`는 오직 단기 계정 생성 작업(`schoolSignupRequests`)에서만 사용되는 상태임을 명시하고, 단기 작업 실패 시 가입 신청은 `approved` 복귀(재시도) 또는 `revoked`/`expired`로 전이됨을 문서화.
     - `teacherJoinRequests`의 8개 유효 상태(`pending`, `approved`, `completing`, `completed`, `rejected`, `withdrawn`, `expired`, `revoked`)가 스키마와 상태 전이도에서 100% 일치함을 검증.
- **회귀시험**:
  - `tests/test_contracts.py::test_legacy_teacher_signup_policy_preservation`
  - `tests/test_contracts.py::test_teacher_join_requests_schema_validation`
  - `tests/test_contracts.py::test_admin_users_and_sessions_schema_validation`
- **수정 파일**: `contracts/teacher-signup-api-spec.json`, `contracts/state-transitions.md`, `contracts/admin-sessions.schema.json`, `tests/test_contracts.py`.

---

### R07: 개발 경로와 실제 통합·브라우저 시험 (Proxy Alignment & Live Emulator Suite)
- **원인 및 수정 내용**:
  1. 개발 프록시 경로 일치:
     `web/src/api.ts`에서 호출하는 기동 점검 엔드포인트를 `/health`에서 Vite 프록시(`/api`) 및 백엔드 라우트와 일치하는 `/api/health`로 변경.
  2. 실제 demo 에뮬레이터 통합 테스트 스위트 완성:
     - `tests/test_emulator_integration.py`를 고정 UID/Firestore 전용 테스트에서 **실제 Auth 에뮬레이터 REST 가입 → Firestore 권한 등록 → cold start 관리자 로그인 → 다중 탭 세션 조회 → Auth 사용자 비활성화 차단 → 세션 로그아웃 폐기**를 검증하는 종단 통합 시험으로 개편.
     - 테스트 완료 후 합성 Auth 사용자 및 Firestore 문서를 원자적으로 삭제 정리.
  3. Java 21 실행 환경 안내 및 검증:
     - 원본 임시 폴더의 캐시된 Java 21(`tmp/firebase-runtime/java21/jdk-21.0.12.1+1-jre`)을 프로세스 한정 `JAVA_HOME` 및 `PATH`로 주입하여 Firebase CLI 에뮬레이터가 정상 구동됨을 실증.
     - 제품 소스 내에 해당 로컬 임시 경로를 고정 import하거나 하드코딩하지 않음.
- **회귀시험**:
  - `tests/test_emulator_integration.py::test_live_demo_emulator_full_lifecycle`
- **수정 파일**: `web/src/api.ts`, `tests/test_emulator_integration.py`, `README.md`.

---

## 3. 시험별 실행 결과 및 재현 명령

모든 명령어는 Windows PowerShell 기준이며 가상환경 및 독립 프로젝트 내부에서 실행됩니다.

### 3.1 Python 단위 테스트 및 스키마 검증 (Mock Suite)
```powershell
cd C:\Users\oswtv\Documents\Codex\thinkgrow-admin
.\.venv\Scripts\pytest.exe -v
```
- **결과**: **30 passed, 1 skipped, 0 failed** (1.97s, exit code 0)
- *비고*: 에뮬레이터가 구동되지 않은 일반 환경에서는 live integration 테스트가 안전하게 skip되며, 인메모리 mock 스위트 30건이 100% 통과합니다.

### 3.2 실제 demo Firebase 에뮬레이터 통합 테스트 (Live Emulator Suite)
```powershell
cd C:\Users\oswtv\Documents\Codex\thinkgrow-admin

# Java 21 프로세스 로컬 지정 (OS 전역 설정 변경 없음)
$env:JAVA_HOME = "C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01\tmp\firebase-runtime\java21\jdk-21.0.12.1+1-jre"
$env:PATH = "$env:JAVA_HOME\bin;" + $env:PATH

# 에뮬레이터 구동 하에 전체 테스트 실행
firebase emulators:exec --project demo-thinkgrow-admin --only auth,firestore ".\.venv\Scripts\pytest.exe -v"
```
- **결과**: **31 passed, 0 skipped, 0 failed** (2.52s, exit code 0)
- *검증 내용*:
  1. `test_live_demo_emulator_full_lifecycle` PASSED
  2. 실제 demo Auth 에뮬레이터(`127.0.0.1:9099`) 및 Firestore 에뮬레이터(`127.0.0.1:8080`)와의 실동작 통신 완료.
  3. `AnonymousCredentials`를 사용하여 실제 GCP ADC나 인터넷 연결 없이 완전히 고립된 로컬 루프백에서 통과.

### 3.3 프런트엔드 UI 이스케이프 및 빌드 검증
```powershell
cd C:\Users\oswtv\Documents\Codex\thinkgrow-admin\web

# 1. UI 이스케이프 보안 테스트
npm test
# 결과: ALL HTML escaping security tests passed! (exit code 0)

# 2. TypeScript 컴파일 및 Vite 번들링
npm run build
# 결과: built in 542ms, dist/ 생성 완료 (exit code 0)
```

---

## 4. 원본 및 연동 체크아웃 보존 상태 확인

1. **원본 임시 폴더** (`C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/`):
   - Git HEAD: `8e270f302ae7aa07bf990bb310f0080d39eaabb3`
   - 추적 파일 변경 없음 (Clean)
   - 미추적 파일 `scripts/server_game_lifecycle.tmp.json` 1개 보존 유지
2. **연동 체크아웃 폴더** (`C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/`):
   - Git HEAD: `8e270f302ae7aa07bf990bb310f0080d39eaabb3`
   - 추적 파일 변경 없음 (Clean)
   - 원격: `https://github.com/oswprogram10-tech/school-class-allinone-platform`

---

## 5. 수용시험(AT) 반영 범위 정정

기존 보고서의 모호한 표현을 다음과 같이 정정합니다:
- **AT01 (관리자·교사·학생·미등록 Auth 계정 구분)**:
  - **로컬 에뮬레이터 및 단위 환경 검증 완료**: 활성 관리자만 세션 발급, 교사/학생/미등록 토큰 403 차단, Auth 계정 비활성화 시 기존 세션 403 즉시 차단 실동작 검증 완료.
  - *별도 운영 도메인 배포 검증은 6단계 배포 작업 범위입니다.*
- **AT02 (별도 주소·쿠키·세션 목적)**:
  - **로컬 환경 검증 완료**: 호스트 전용 `__session` 쿠키 사양 준수, `purpose: admin` 검증으로 교사 세션 오용 401 차단, 다중 탭 파생 CSRF 토큰 일치 및 독립 로그아웃 실동작 검증 완료.
  - *별도 운영 Hosting 사이트 및 Cloud Run 실배포 검증은 6단계 배포 작업 범위입니다.*
- **AT24 (로컬 폴더·저장소 분리)**:
  - **완료**: 원본, 연동 체크아웃, 새 관리자 프로젝트 3곳의 완전한 파일·저장소 분리 및 상호 import 없음 확인.
- *AT03~AT23, AT25는 2~7단계(학교·초대 코드·가입 심사 등) 범위이므로 이번 단계의 완료 범위가 아닙니다.*
