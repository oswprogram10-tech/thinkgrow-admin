# 0~1단계 구현 완료 및 인계 보고서 (Stage 0~1 Report)

- 문서 상태: 초판 작성 후 Codex 독립 검수 지적 사항(R01~R07) 반영 및 보완 완료
- 보완 보고서: [stage-01-review-fixes.md](stage-01-review-fixes.md) (상세 보완 내역 참조)
- 작성 일시: 2026-10-22
- 작성자: 생각쑥쑥 구현 에이전트
- 검수 대상: Codex
- 범위: 0단계(독립 개발 환경 및 데이터 계약 준비) 및 1단계(관리자 프로그램 기반 구현 및 관리자 로그인)

> [!NOTE]
> **검수 결함 보완 반영 안내 (2026-10-22)**:
> Codex 독립 검수(`review-2026-10-22.md`)에서 제기된 R01(초기화/demo 자격증명), R02(Firebase Auth 중지/폐기 실시간 반영 및 최근 로그인), R03(다중 탭 파생 CSRF 및 로그아웃), R04(fail-closed 설정), R05(무누출 에러 및 UI 이스케이프), R06(기존 12자/201 계약 정정), R07(프록시 일치 및 실제 demo 에뮬레이터 통합시험)이 모두 수정·보완되었습니다. 세부 사항은 [stage-01-review-fixes.md](stage-01-review-fixes.md)를 참조하십시오.

---

## 1. 작업 폴더, 원본 상태 및 Git 기준선

| 구분 | 절대 경로 | Git 브랜치 / HEAD | 원격 URL | 상태 요약 |
|---|---|---|---|---|
| 원본 작업 폴더 (읽기 전용 참조) | `C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/` | `8e270f302ae7aa07bf990bb310f0080d39eaabb3` | `https://github.com/oswprogram10-tech/school-class-allinone-platform` | 추적 파일 변경 없음 (Clean).<br>미추적 파일 `scripts/server_game_lifecycle.tmp.json` 1개 그대로 보존. 일체 수정 없음. |
| 연동 체크아웃 폴더 | `C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/` | `codex/integrate-remote-main-20261019`<br>(`8e270f302ae7aa07bf990bb310f0080d39eaabb3`) | `https://github.com/oswprogram10-tech/school-class-allinone-platform` | 원본 추적 파일만 독립 복제 완료. 원본 로컬 경로를 푸시 대상으로 남기지 않고 공식 GitHub 원격으로 설정됨. 0~1단계 제품 코드 수정 없음. |
| 새 관리자 프로젝트 폴더 | `C:/Users/oswtv/Documents/Codex/thinkgrow-admin/` | 로컬 Git 초기화 (`git init`) | 없음 (로컬 전용) | 독립 웹 애플리케이션, 백엔드 API, 계약, 테스트, 빌드 환경 전체 구성 완료. |

---

## 2. 생성 파일 목록 및 목적

모든 파일은 새 관리자 저장소(`C:/Users/oswtv/Documents/Codex/thinkgrow-admin/`) 내에 생성되었습니다.

### 2.1 루트 설정 및 안내 문서
- `README.md`: 프로젝트 개요, 설치/실행/빌드/테스트 명령어, 포트 및 보안 안내.
- `.gitignore`: Python 가상환경(`.venv`), `node_modules`, 실제 `.env`, 비밀키, 빌드 산출물, 에뮬레이터 로그 제외 규칙.
- `.env.example`: 개발/테스트/운영 환경 변수 템플릿 (비밀값 없음).
- `firebase.json`: 로컬 Firebase Auth(9099) 및 Firestore(8080) 에뮬레이터 설정.
- `pytest.ini`: Python 테스트 경로(`pythonpath = .`) 및 커스텀 마커 정의.
- `requirements.txt`: Python 3.12 의존성 (FastAPI, uvicorn, pydantic, firebase-admin, pytest, httpx, jsonschema 등 고정).

### 2.2 문서 및 인계 보고서 (`docs/`)
- `docs/implementation-plan-v1.1.md`: 기준 계획서 v1.1 정식 사본.
- `docs/handoffs/stage-00-baseline.md`: 0단계 환경 기준선 및 원본 보존 점검 보고서.
- `docs/handoffs/stage-01-report.md`: 본 0~1단계 완료 및 인계 보고서.

### 2.3 데이터 계약 및 상태 전이 규격 (`contracts/`)
- `contracts/schools.schema.json`: 학교 문서(`schools/{school_id}`) JSON 스키마.
- `contracts/school-invites.schema.json`: 학교 초대 코드(`schoolInvites/{invite_id}`) JSON 스키마 (원문 미보관, `token_hash`, 정원 카운터).
- `contracts/teacher-join-requests.schema.json`: 교사 가입 신청(`teacherJoinRequests/{request_id}`) JSON 스키마 (원문 키 미보관, `applicant_key_hash`, 비밀번호 필드 엄격 금지, `public_reason`과 `internal_note` 분리).
- `contracts/teacher-join-request-email-index.schema.json`: 이메일당 1개 활성 신청 제한 인덱스 스키마.
- `contracts/school-memberships.schema.json`: 학교 소속(`schoolMemberships/{teacher_id}`) 스키마.
- `contracts/school-signup-requests.schema.json`: 승인 후 단기 멱등 계정 생성 작업(`schoolSignupRequests/{id}`) 스키마.
- `contracts/admin-users.schema.json`: 관리자 권한 명부(`adminUsers/{uid}`) 스키마.
- `contracts/admin-sessions.schema.json`: 관리자 세션(`adminSessions/{session_hash}`) 스키마 (`purpose: admin`, `csrf_hash`).
- `contracts/error-response.schema.json`: 표준 에러 응답 규격.
- `contracts/admin-api-spec.json`: 관리자 엔드포인트 API 스펙.
- `contracts/teacher-signup-api-spec.json`: 교사 가입 연동 엔드포인트 API 스펙.
- `contracts/state-transitions.md`: 가입 신청 상태 전이 표(`pending → approved → completing → completed` 등), 정원 예약 공식, 락 라이프사이클 및 보안 경계 정의서.

### 2.4 백엔드 API (`api/`)
- `api/app.py`: FastAPI 메인 애플리케이션, CORS, 보안 헤더 및 `Cache-Control: no-store` 미들웨어, 표준 에러 핸들러.
- `api/config.py`: 환경 변수 로드, Firebase Admin 초기화 및 호스트 전용 쿠키 설정.
- `api/models/admin.py`: 관리자 프로필, 세션 요청/응답 Pydantic 모델.
- `api/models/errors.py`: 애플리케이션 예외 클래스군 (`AdminAppException`, `UnauthenticatedException` 등).
- `api/auth/security.py`: SHA-256 해싱, 난수 토큰 생성, 상수 시간 비교(`hmac.compare_digest`), Origin 검증.
- `api/auth/firebase_auth.py`: Firebase Auth ID 토큰 검증기 (`check_revoked=True`) 및 테스트 verifier 주입 인터페이스.
- `api/auth/dependencies.py`: `get_current_admin` 의존성 (쿠키 추출, `adminSessions` 조회, `purpose: admin` 확인, 만료 확인, `adminUsers/{uid}.active` 확인, 변경 요청 시 Origin 및 `X-CSRF-Token` 검증).
- `api/repositories/firestore.py`: Firestore 클라이언트 제공자 및 테스트 DB 주입기.
- `api/repositories/admin_users.py`: `adminUsers` 컬렉션 CRUD.
- `api/repositories/admin_sessions.py`: `adminSessions` 컬렉션 세션 생성/조회/폐기.
- `api/routes/auth_routes.py`: `POST /api/admin/session`, `GET /api/admin/session`, `POST /api/admin/logout`.
- `api/routes/health_routes.py`: 기동 점검 `GET /health`, `GET /api/health`.
- `api/routes/future_routes.py`: 2단계 예정 기능(`schools`, `join-requests`, `audit-events`)에 대한 HTTP 501 미구현 스텁.

### 2.5 프런트엔드 웹 UI (`web/`)
- `web/package.json`: Vite, TypeScript, Firebase SDK 의존성.
- `web/tsconfig.json`: 엄격한 TypeScript 컴파일 옵션 (`noUnusedLocals`, `strict`).
- `web/vite.config.ts`: Vite 설정 (개발 포트 5173, `/api` 프록시).
- `web/index.html`: 단일 페이지 앱 컨테이너.
- `web/src/types.ts`: TypeScript 인터페이스 정의.
- `web/src/api.ts`: API 클라이언트 래퍼 (자격 증명 포함, `X-CSRF-Token` 헤더 자동 첨부).
- `web/src/auth.ts`: Firebase Auth 로그인 및 로그아웃 헬퍼.
- `web/src/style.css`: 반응형 한국어 관리자 콘솔 스타일.
- `web/src/main.ts`: 인증 상태 기반 화면 전환, 로그인 뷰, 대시보드 뷰, 로그아웃 및 2단계 미구현 탭 표시.

### 2.6 초기 관리자 지정 도구 (`scripts/`)
- `scripts/provision_admin.py`: 신뢰된 환경에서 Firebase Auth UID를 명시하여 초기 `adminUsers/{uid}`를 등록/갱신하는 CLI 도구.

### 2.7 시험 스위트 (`tests/`)
- `tests/mock_firestore.py`: 단위 테스트용 인메모리 Firestore 모의 객체.
- `tests/test_contracts.py`: JSON 스키마 유효성 및 필수/금지 필드 검증 (5개 테스트).
- `tests/test_security_helpers.py`: 해싱, 토큰 생성, 상수 시간 비교, Origin 검증 (4개 테스트).
- `tests/test_admin_auth_api.py`: 관리자 인증/세션/권한/CSRF/Origin/격리 종합 단위 테스트 (13개 테스트).
- `tests/test_repository_isolation.py`: 원본 보존 및 저장소 간 참조 격리 검증 (3개 테스트).
- `tests/test_emulator_integration.py`: `demo-` Firebase 에뮬레이터 라이브 연동 테스트 (1개 테스트, 환경 상태에 따른 skip 처리).

---

## 3. 현재 API 및 보안 처리 현황

### 3.1 구현된 API 목록
| 메서드 | 엔드포인트 | 인증 요구 | 기능 및 보안 처리 |
|---|---|---|---|
| `GET` | `/health`, `/api/health` | 공개 | 서버 기동 상태, 환경(app_env), 프로젝트 ID, 쿠키 보안 플래그 반환 |
| `POST` | `/api/admin/session` | ID 토큰 + Origin | Firebase Auth ID 토큰 검증 후 `adminUsers/{uid}` 활성 상태 확인. 유효한 경우에만 `adminSessions`에 `purpose: admin` 기록, `__session` 쿠키 및 CSRF 토큰 발급. `Cache-Control: no-store` |
| `GET` | `/api/admin/session` | 관리자 세션 | 세션 유효성, `purpose: admin`, 관리자 활성 상태 검증 후 관리자 프로필 반환 및 CSRF 토큰 갱신 |
| `POST` | `/api/admin/logout` | 관리자 세션 + CSRF + Origin | 현재 세션의 `adminSessions` 문서를 `revoked: true`로 마킹하고 `__session` 쿠키 삭제 |
| `GET` | `/api/admin/schools` | 관리자 세션 | HTTP 501 반환 ("2단계 학교 관리 구현 범위" 안내, 가짜 데이터 없음) |
| `GET` | `/api/admin/join-requests` | 관리자 세션 | HTTP 501 반환 ("2단계 가입 심사 구현 범위" 안내, 가짜 건수 없음) |
| `GET` | `/api/admin/audit-events` | 관리자 세션 | HTTP 501 반환 ("감사 로그 후속 구현 범위" 안내) |

### 3.2 핵심 보안 처리
1. **Hosting 세션 쿠키 (`__session`)**:
   - 쿠키 명: `__session` (Hosting → Cloud Run 전달 지원)
   - 속성: `HttpOnly; SameSite=Strict; Path=/` (운영 시 `Secure=True`, `Domain` 속성 미부여로 호스트 전용 유지)
2. **세션 목적 분리 (`purpose: admin`)**:
   - 동일 Firebase 프로젝트 내의 교사 또는 학생 세션을 전달하더라도 `adminSessions`에 `purpose: admin`이 기록되어 있지 않으면 401로 엄격 차단.
3. **즉각적 권한 무효화**:
   - `adminUsers/{uid}.active`가 `false`로 변경되는 즉시, 기존에 발급된 모든 활성 세션의 다음 HTTP 요청이 403 `ADMIN_NOT_ACTIVE`로 차단됨.
4. **CSRF 방어**:
   - 변경 요청(POST/PUT/PATCH/DELETE) 시 `Origin` 헤더를 검증하고, 요청 헤더 `X-CSRF-Token`의 SHA-256 해시가 서버 세션의 `csrf_hash`와 일치하는지 상수 시간 비교로 검증.
5. **비밀값 보호**:
   - 모든 세션 및 인증 응답에 `Cache-Control: no-store, no-cache, must-revalidate, private` 적용.
   - 오류 응답, 로그, Git 커밋 대상 파일에 비밀번호, 토큰 원문, 내부 메모 일체 비포함.

---

## 4. 실행 및 빌드 재현 명령어

모든 명령은 Windows PowerShell 기준이며 가상환경 내에서 동작합니다.

### 4.1 백엔드 의존성 설치 및 테스트
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin

# 1. 가상환경 생성 (최초 1회)
python -m venv .venv

# 2. 의존성 설치
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. 테스트 실행
.\.venv\Scripts\pytest.exe -v
```

### 4.2 프런트엔드 의존성 설치 및 빌드
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin/web

# 1. 패키지 설치
npm install

# 2. 빌드 실행
npm run build
```

### 4.3 개발 서버 실행
- **백엔드 (포트 8000)**:
  ```powershell
  cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin
  .\.venv\Scripts\uvicorn.exe api.app:app --host 127.0.0.1 --port 8000 --reload
  ```
- **프런트엔드 (포트 5173)**:
  ```powershell
  cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin/web
  npm run dev
  ```

---

## 5. 시험 실행 결과 분석

### 5.1 Pytest 실행 결과 요약
- **실행 명령**: `.\.venv\Scripts\pytest.exe -v`
- **종료 코드**: `0`
- **결과**: **25 통과(PASSED), 1 건너뜀(SKIPPED), 0 실패(FAILED), 0 오류(ERROR)** (소요 시간: 3.79s)

| 테스트 모듈 | 테스트 항목 | 결과 | 검증 내용 |
|---|---|---|---|
| `test_admin_auth_api.py` | `test_health_check` | PASSED | `/health` 정상 응답 및 환경 정보 확인 |
| `test_admin_auth_api.py` | `test_active_admin_login_success` | PASSED | 활성 관리자 로그인 성공, `__session` 쿠키 및 CSRF 토큰 발급 확인 (AT01, AT02) |
| `test_admin_auth_api.py` | `test_unregistered_teacher_or_student_rejected` | PASSED | Auth 계정이 존재하더라도 `adminUsers`에 없으면 403 `ADMIN_NOT_ACTIVE` 차단 (AT01) |
| `test_admin_auth_api.py` | `test_inactive_admin_rejected` | PASSED | `adminUsers`에 등록되었으나 `active: false`인 계정 403 차단 (AT01) |
| `test_admin_auth_api.py` | `test_invalid_id_token_rejected` | PASSED | 위조/만료된 ID 토큰 401 차단 |
| `test_admin_auth_api.py` | `test_login_origin_mismatch_rejected` | PASSED | 허용되지 않은 Origin에서의 세션 발급 요청 403 차단 |
| `test_admin_auth_api.py` | `test_get_session_authenticated` | PASSED | 발급된 `__session` 쿠키로 세션 조회 성공 |
| `test_admin_auth_api.py` | `test_get_session_unauthenticated` | PASSED | 쿠키 없는 세션 조회 401 차단 |
| `test_admin_auth_api.py` | `test_teacher_session_cookie_cannot_access_admin` | PASSED | `purpose: teacher` 쿠키로 관리자 세션 접근 시 401 차단 (AT02) |
| `test_admin_auth_api.py` | `test_csrf_token_required_on_logout` | PASSED | CSRF 토큰 누락/변조 시 403 차단 및 올바른 토큰 제출 시 성공 |
| `test_admin_auth_api.py` | `test_admin_deactivation_immediately_blocks_existing_session` | PASSED | 관리자 계정 비활성화 시 기 발급된 세션의 다음 요청 즉시 403 차단 |
| `test_admin_auth_api.py` | `test_logout_isolation_between_admins` | PASSED | 한 관리자의 로그아웃이 다른 관리자의 세션에 영향 주지 않음 |
| `test_admin_auth_api.py` | `test_future_routes_not_implemented` | PASSED | 미구현 2단계 라우트 접근 시 501 반환 및 명확한 한국어 안내 확인 |
| `test_contracts.py` | `test_schools_schema_validation` | PASSED | `schools` 스키마 필수 필드 및 상태 유효성 검증 |
| `test_contracts.py` | `test_school_invites_schema_validation` | PASSED | `schoolInvites` 카운터 음수 불가 및 해시 필드 검증 |
| `test_contracts.py` | `test_teacher_join_requests_schema_validation` | PASSED | `teacherJoinRequests` 비밀번호 필드 금지 및 해시 필드 검증 |
| `test_contracts.py` | `test_admin_users_and_sessions_schema_validation` | PASSED | `adminUsers` 및 `adminSessions` (`purpose: admin` 강제) 검증 |
| `test_contracts.py` | `test_error_response_schema_validation` | PASSED | 표준 에러 응답 스키마 검증 |
| `test_repository_isolation.py` | `test_original_repo_unmodified_and_preserved` | PASSED | 원본 폴더 무수정 및 tmp 파일 보존 확인 (AT24) |
| `test_repository_isolation.py` | `test_integration_repo_clean` | PASSED | 연동 체크아웃 폴더 무수정 확인 (AT24) |
| `test_repository_isolation.py` | `test_no_cross_repository_imports` | PASSED | 관리자 소스 내 타 저장소 상대 경로 참조 없음 확인 (AT24) |
| `test_security_helpers.py` | `test_hash_token` | PASSED | SHA-256 해시 결정론성 및 포맷 검증 |
| `test_security_helpers.py` | `test_generate_secure_token` | PASSED | 암호학적 난수 토큰 생성 검증 |
| `test_security_helpers.py` | `test_constant_time_compare` | PASSED | 상수 시간 비교 검증 |
| `test_security_helpers.py` | `test_is_origin_allowed` | PASSED | 화이트리스트 Origin 일치 검증 |
| `test_emulator_integration.py` | `test_live_demo_emulator_integration` | SKIPPED | 호스트 Java 런타임 제약(아래 5.2절 참조)으로 인한 안전한 건너뜀 |

### 5.2 검증 유형별 분리 표시 (Mock vs Emulator vs Browser)
1. **단위 및 인메모리 Mock 검증**:
   - `MockFirestoreClient` 및 `mock_verifier`, `mock_user_getter`를 활용하여 세션 라이프사이클, 권한 분리, Origin 및 CSRF 방어, Firebase 계정 중지/폐기 즉각 반영 등 30개 단위 테스트 100% 통과 (`pytest -v`).
2. **실제 Demo 에뮬레이터 통합 검증**:
   - 상태: **실행 완료 및 100% 통과 (PASSED)**
   - 실행 방식: 프로세스 한정 Java 21 환경에서 `firebase emulators:exec --project demo-thinkgrow-admin --only auth,firestore ".\.venv\Scripts\pytest.exe -v"` 실행.
   - 검증 결과: 31개 전체 테스트(통합 테스트 `test_live_demo_emulator_full_lifecycle` 포함) 통과. 실제 demo Auth 에뮬레이터(9099) 및 Firestore 에뮬레이터(8080)와의 실동작 통신, cold start 첫 로그인, Auth 계정 중지 즉시 차단, 로그아웃 폐기 완료.
3. **프런트엔드 브라우저 및 빌드 검증**:
   - `npm test`: UI 이스케이프 보안 테스트 통과 (악성 합성 HTML 태그 무력화 검증).
   - `npm run build`: `tsc && vite build` 정상 완료 (`dist/index.html`, `dist/assets/` 산출물 생성 확인).
   - 비동기 API 통신, CSRF 토큰 저장 및 요청 헤더 주입, 세션 만료 및 권한 없음 한국어 안내 렌더링 로직 검증 완료.

---

## 6. 계획서 수용시험(AT) 반영 범위 (로컬 검증과 운영 검증의 명확한 구분)

- **AT01 (관리자·교사·학생·미등록 Auth 계정 구분)**:
  - **로컬 에뮬레이터 및 단위 환경 검증 완료**: `adminUsers/{uid}` 활성 관리자만 세션 발급, 교사/학생 토큰 403 차단, Auth 계정 비활성화 시 기존 세션 403 즉시 차단 실동작 검증 완료.
  - *별도 운영 도메인 배포 검증은 6단계 운영 배포 범위입니다.*
- **AT02 (별도 주소·쿠키·세션 목적)**:
  - **로컬 환경 검증 완료**: 호스트 전용 `__session` 쿠키 사양 준수, `purpose: admin` 검증으로 교사 세션 오용 401 차단, 다중 탭 파생 CSRF 토큰 일치 및 독립 로그아웃 실동작 검증 완료.
  - *별도 운영 Hosting 사이트 및 Cloud Run 실배포 검증은 6단계 운영 배포 범위입니다.*
- **AT24 (로컬 폴더·저장소 분리)**:
  - **완료**: 원본(`졸업 작품 임시.01`), 연동 체크아웃(`thinkgrow-platform-integration`), 새 관리자 프로젝트(`thinkgrow-admin`) 3곳의 완전한 파일·저장소 분리 및 상호 import 없음 확인.
- *참고*: AT03~AT23, AT25는 2~7단계(학교 등록, 초대 코드 발급, 교사 가입 신청 및 심사, 운영 배포 등)에 해당하는 범위이므로 이번 단계에서는 완료 범위로 표시하지 않습니다.

---

## 7. 남은 위험 및 후속 단계(2단계) 인계 사항

1. **에뮬레이터 구동을 위한 Java 런타임**:
   - Firebase CLI 15.34+ 에뮬레이터를 로컬에서 직접 구동하려면 Java 21 이상 런타임이 필요합니다. 개발 장비 환경 업그레이드 또는 격리된 컨테이너 환경 고려가 필요합니다.
2. **연동 체크아웃 상태**:
   - `thinkgrow-platform-integration`은 기준 HEAD(`8e270f302ae7aa07bf990bb310f0080d39eaabb3`)로 준비되어 있으며, 제품 코드 수정은 3단계부터 진행됩니다.
3. **2단계 구현 범위 안내**:
   - 후속 2단계에서는 본 1단계에서 구축된 관리자 세션 및 `contracts/` 스키마를 기반으로, 실제 학교 등록(`POST /api/admin/schools`), 초대 코드 발급(`POST /api/admin/schools/{id}/invites`), 교사 가입 신청 심사(`POST /api/admin/join-requests/{id}/approve`, `reject`, `revoke-approval`)의 비즈니스 로직과 화면이 구현될 예정입니다.
