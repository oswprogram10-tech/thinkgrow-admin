# 생각쑥쑥 학교·초대 코드 관리자 프로그램 — 2단계 완료 및 검수 보완 보고서

- **작성일자:** 2026-10-22
- **작성자:** Antigravity (구현 에이전트)
- **대상 저장소:** `C:/Users/oswtv/Documents/Codex/thinkgrow-admin/`
- **검수자:** Codex (독립 검수)
- **관련 문서:**
  - 기준 계획서: `thinkgrow-admin/docs/implementation-plan-v1.1.md`
  - 복합 인덱스 명세: `thinkgrow-admin/contracts/firestore-indexes.md`
  - API 계약 명세: `thinkgrow-admin/contracts/admin-api-spec.json`

---

## 1. 개요 및 검수 결함 보완 요약

독립 검수 지시서에서 지적된 7대 결함(P1 6건, P2 1건)을 모두 해결하였으며, 모든 비즈니스 로직과 데이터 트랜잭션, API 계약, 프론트엔드 연동, 단위 및 실 에뮬레이터 시험을 보완 완료하였습니다.

### 결함별 조치 내역

| 결함 ID | 결함 내용 | 조치 및 구현 내역 |
|---|---|---|
| **P1-1** | 가입이 닫힌 학교의 초대 발급·회전 허용 | `issue_invite` 및 `rotate_invite`를 Firestore 트랜잭션으로 원자화하고, 학교 문서의 `status == 'active'`를 서버 트랜잭션 기준으로 엄격히 검증. `enrollment_closed` 또는 `archived` 상태에서는 409 Conflict로 즉시 거절. |
| **P1-2** | 만료·불일치 신청의 승인 허용 | `approve_join_request` 트랜잭션 내에서 `request_expires_at > server UTC now`, `request.school_id == invite.school_id`, `request.invite_generation == invite.generation`을 엄격히 검증. 만료 신청은 `expired` 상태로 확정하고 409 거부하여 정원 미예약 불변식 보장. |
| **P1-3** | `collection.stream()` 전체 스캔 목록 조회 | `schools.py`, `join_requests.py`, `audit.py`, `invites.py`의 전체 컬렉션 클라이언트 스캔을 제거하고, Firestore 쿼리 필터, 정렬, `.limit(page_size + 1)`, 정렬값+문서 ID 기반 커서(`cursor`) 페이징을 구현. 커서는 필터 일치 여부를 확인하며, 암호학적 서명 토큰은 아님을 문서화. |
| **P1-4** | revision 검사와 멱등 기록 비원자성 | `update_school`의 revision 검증과 갱신을 단일 Firestore 트랜잭션으로 원자화. `create_school`과 `issue_invite`의 멱등 `request_id` 확인·자원 생성·완료 기록을 트랜잭션 내에서 일괄 확정. 멱등 재시도 시 비밀 원문 코드는 DB에 저장하지 않고 재발급 안내 반환. |
| **P1-5** | 마지막 정원 경쟁의 실제 병렬 시험 부재 | 실 demo Firestore Emulator 상에서 서로 다른 두 관리자 세션이 1석 남은 초대 코드의 두 대기 신청을 `ThreadPoolExecutor`를 통해 **실제 동시 병렬 요청**으로 승인하는 회귀시험(`test_live_emulator_parallel_last_seat_competition`) 구현 및 통과 (정확히 1건 200, 1건 409 검증). |
| **P1-6** | API 계약과 실행 응답 불일치 | `contracts/admin-api-spec.json` 기준에 맞춰 `POST /api/admin/schools`는 201 Created 및 `{school: ...}` 응답으로 통일, 초대 발급/회전은 201 Created 반환, 학교 검색 파라미터는 `query`로 일치. 자동 계약 부합 시험(`test_admin_api_spec_route_conformance`) 추가. |
| **P2-1** | 가짜 학교 구성원 200 빈 응답 | `GET /api/admin/schools/{school_id}/members`의 가짜 200 빈 목록 응답을 제거하고, 4단계 구현 예정임을 명시하는 501 `NOT_IMPLEMENTED` 응답으로 정정. |

---

## 2. 세부 구현 및 아키텍처 변경

### 2.1 저장소 계층 원자화 및 불변식 보장
- [**`api/repositories/operations.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/api/repositories/operations.py):
  - `check_and_reserve_operation`: 트랜잭션 내에서 `adminOperationRequests/{operation}_{request_id}`를 원자적으로 조회하여 중복 생성 방지 및 페이로드 변경 시 409 Conflict 차단.
  - `complete_operation_in_transaction`: 동일 트랜잭션 내에서 작업 완료를 기록하여 side effect와 멱등 기록이 분리되지 않도록 원자화.
- [**`api/repositories/schools.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/api/repositories/schools.py):
  - `create_school`: 트랜잭션 내에서 멱등성 검증, 학교 문서 생성, 멱등 기록 완료, 감사 로그 저장을 일괄 수행.
  - `update_school`: 트랜잭션 내에서 학교 문서를 잠금 읽기한 뒤 `current["revision"] == expected_revision` 검증 후 갱신 및 감사 로그 기록.
  - `list_schools`: `name_key` 접두어 범위 쿼리(`>= norm`, `<= norm + '\uf8ff'`), 상태 필터, 정렬, `limit(page_size + 1)` 및 정렬값+문서 ID 커서를 적용. `total_count`는 집계 쿼리로 계산하며 전체 문서 다운로드 대체 경로는 사용하지 않음.
- [**`api/repositories/invites.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/api/repositories/invites.py):
  - `issue_invite`: 트랜잭션 내에서 대상 학교 `status == 'active'`를 확인. `enrollment_closed` 및 `archived` 시 409 Conflict 차단.
  - `rotate_invite`: 트랜잭션 내에서 기존 초대 코드의 revision 검증과 함께 소속 학교의 `status == 'active'`를 동시 확인.
  - `list_invites_for_school`: `generation` 내림차순 및 커서 기반 상한 페이징 적용.
- [**`api/repositories/join_requests.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/api/repositories/join_requests.py):
  - `approve_join_request`: 트랜잭션 내에서 만료 여부(`request_expires_at > server UTC now`), 학교 일치(`request.school_id == invite.school_id`), 세대 일치(`request.invite_generation == invite.generation`), 잔여 정원(`successful_uses + reserved_uses < max_uses`)을 원자적으로 확인. 만료 시 `expired` 상태로 갱신 후 409 반환(정원 미예약 불변식 보장).
  - `list_join_requests`: 생성일시 내림차순+문서 ID 안정 정렬, 상태/학교 필터, `limit(page_size + 1)` 및 정렬값+문서 ID 커서 적용.

### 2.2 API 계약 일치 (`api/routes/`)
- [**`api/routes/schools_routes.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/api/routes/schools_routes.py):
  - `POST /api/admin/schools`: HTTP 201 Created 반환, 응답 본문 `{ "school": SchoolResponse }`.
  - `GET /api/admin/schools`: `query` 파라미터 기준 검색 및 `cursor` 페이징.
  - `GET /api/admin/schools/{school_id}/members`: 501 `NOT_IMPLEMENTED` 반환.
- [**`api/routes/invites_routes.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/api/routes/invites_routes.py):
  - `POST /api/admin/schools/{school_id}/invites`: HTTP 201 Created 반환.
  - `POST /api/admin/invites/{invite_id}/rotate`: HTTP 201 Created 반환.

### 2.3 프론트엔드 연동 갱신 (`web/src/`)
- [**`web/src/types.ts`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/web/src/types.ts) 및 [**`web/src/api.ts`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/web/src/api.ts):
  - `SchoolCreateResponse` (`{ school: School }`) 모델 반영.
  - 학교 검색 시 `query` 파라미터 전송.
  - 가짜 학교 구성원 호출 UI 제거.

---

## 3. 계획서 인수 기준(AT) 최종 검증 증거

| 기준 ID | 내용 | 검증 결과 | 실제 시험 증거 및 파일 |
|---|---|---|---|
| **AT03** | 학교 두 곳과 각 코드 | 학교 A 코드는 학교 A에만 귀속되며, 학교 B로 신청 불가 및 학교-코드 불일치 승인 차단 확인 | `tests/test_join_requests_api.py::test_approve_mismatch_and_revoked_invite_blocked` |
| **AT04** | 코드·승인 만료/취소·횟수 소진·가입 닫힘 | 1) 학교 `enrollment_closed`/`archived` 시 발급·회전 차단<br/>2) 신청 만료 시 승인 차단 및 정원 0석 불변식 확인 | `tests/test_invites_api.py::test_school_status_blocks_issue_and_rotation`<br/>`tests/test_join_requests_api.py::test_approve_request_expiration_boundary` |
| **AT05** | 원문 코드 유출 경계 | 원문 코드는 발급/회전 시 1회만 제공되며, DB·감사로그·목록응답·URL에 단방향 SHA-256 해시만 저장됨을 검증 | `tests/test_invites_api.py::test_issue_invite_and_leak_free_storage`<br/>`tests/test_audit_api.py::test_audit_logging_and_sanitization` |
| **AT06** | 마지막 1자리 동시 승인 경쟁 | **실제 ThreadPoolExecutor 2스레드 병렬 요청 시험:** 실 demo Firestore 에뮬레이터에서 1석 남은 코드로 2건 동시 승인 경합 시 정확히 1건만 200, 1건은 409 거절되고 최종 `reserved_uses == 1` 불변식 증명 | `tests/test_emulator_integration.py::test_live_emulator_parallel_last_seat_competition` |
| **AT14** | 변경 버전 충돌 및 중복 클릭 방지 | 1) 트랜잭션 내 `expected_revision` 불일치 시 409 거절<br/>2) 멱등 `request_id` 동일 요청 시 자원 중복 생성 방지 확인 | `tests/test_schools_api.py::test_update_school_and_concurrency`<br/>`tests/test_schools_api.py::test_create_and_list_schools` |
| **AT19** | 신청 심사 상태 및 동시 결정 | pending → approved (정원 예약), rejected, revoked (정원 회수) 상태 전이 및 감사 기록 일관성 확인 | `tests/test_join_requests_api.py::test_approve_and_capacity_exhaustion` |

---

## 4. 로컬 시험 및 빌드 실행 로그

### 4.1 Python 단위 시험 (`pytest -m "not emulator"`)
```powershell
Set-Location "C:\Users\oswtv\Documents\Codex\thinkgrow-admin"
.\.venv\Scripts\pytest.exe -m "not emulator"

============================= test session starts =============================
platform win32 -- Python 3.12.9, pytest-8.3.3, pluggy-1.7.0
rootdir: C:\Users\oswtv\Documents\Codex\thinkgrow-admin
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.15.1
collected 54 items / 3 deselected / 51 selected

tests\test_admin_auth_api.py ................                            [ 31%]
tests\test_audit_api.py ..                                               [ 35%]
tests\test_contracts.py .........                                        [ 52%]
tests\test_invites_api.py ....                                           [ 60%]
tests\test_join_requests_api.py .......                                  [ 74%]
tests\test_repository_isolation.py ...                                   [ 80%]
tests\test_schools_api.py .....                                          [ 90%]
tests\test_security_helpers.py .....                                     [100%]

================= 51 passed, 3 deselected, 1 warning in 1.29s =================
# 종료 코드: 0 (전체 51건 통과)
```

### 4.2 Firebase 실 에뮬레이터 통합 시험 (`pytest -m emulator`)
```powershell
$env:JAVA_HOME = "C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01\tmp\firebase-runtime\java21\jdk-21.0.12.1+1-jre"
$env:PATH = "$env:JAVA_HOME\bin;" + $env:PATH
Set-Location "C:\Users\oswtv\Documents\Codex\thinkgrow-admin"
npx firebase emulators:exec --project demo-thinkgrow-admin --only auth,firestore ".\.venv\Scripts\pytest.exe -m emulator"

i  emulators: Starting emulators: auth, firestore
i  emulators: Detected demo project ID "demo-thinkgrow-admin"
+  firestore: Firestore Emulator was started in standard edition.
+  firestore: Firestore Emulator UI websocket is running on 9150.
i  Running script: .\.venv\Scripts\pytest.exe -m emulator
============================= test session starts =============================
collected 54 items / 51 deselected / 3 selected

tests\test_emulator_integration.py ...                                   [100%]

================ 3 passed, 51 deselected, 4 warnings in 2.78s =================
+  Script exited successfully (code 0)
i  emulators: Shutting down emulators.
# 종료 코드: 0 (전체 3건 통과, 0건 건너뜀)
```
- **실행된 3개 시나리오:**
  1. `test_live_demo_emulator_full_lifecycle`: 실 Auth 에뮬레이터 ID 토큰 발급 및 콜드 스타트 로그인, 세션 검증, 계정 비활성화 시 즉각 세션 차단, 로그아웃 검증.
  2. `test_live_demo_emulator_stage2_lifecycle`: 실 Firestore 에뮬레이터 상에서 학교 등록(201) → 초대 코드 발급(201, 원문 미저장 AT05) → 트랜잭션 승인(정원 예약) → 초대 코드 회전(201) → 승인 취소(정원 회수) → 감사 로그 검증.
  3. `test_live_emulator_parallel_last_seat_competition`: 1석 남은 초대 코드에 대해 **2개 스레드가 동시 승인 경합 시 1건 200, 1건 409 거절, 최종 정원 1석 일치 검증**.

### 4.3 프론트엔드 XSS 이스케이프 시험 및 번들 빌드
```powershell
Set-Location "C:\Users\oswtv\Documents\Codex\thinkgrow-admin\web"
npm test
> node test-ui-escape.mjs
ALL HTML escaping security tests passed! (모의 응답 UI 이스케이프 검증 완료)
# 안내: 본 npm test는 단위 UI 이스케이프 검증 스크립트이며, 전체 브라우저 E2E는 수행되지 않았습니다.

npm run build
> tsc && vite build
vite v5.4.21 building for production...
✓ 17 modules transformed.
dist/index.html                   0.53 kB │ gzip:  0.42 kB
dist/assets/index-C5oWoEqU.css    7.73 kB │ gzip:  2.23 kB
dist/assets/index-C_04PK8D.js   203.08 kB │ gzip: 44.09 kB
✓ built in 992ms
# 종료 코드: 0
```

---

## 5. 저장소 격리 및 기준선 보존 확인
- **원본 확인 폴더 (`.../work/졸업 작품 임시.01/`):** 수정 없음 (Read-only 보존).
- **연동 체크아웃 (`thinkgrow-platform-integration/`):** 변경 없음 (`nothing to commit, working tree clean`).
- **관리자 폴더 (`thinkgrow-admin/`):** Git 커밋/푸시/PR 생성 일체 없음.
- **운영 데이터 보호:** 운영 Firebase/Firestore 접근 및 운영 자원 생성 차단.

---

## 6. 남은 위험과 3단계 작업 경계

1. **Firestore 복합 인덱스 배포 필요성:**
   - 로컬 Firestore Emulator는 인덱스 규칙 없이 메모리 상에서 동작하지만, 실제 환경 배포 시 [`contracts/firestore-indexes.md`](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/contracts/firestore-indexes.md)에 기술된 복합 인덱스가 사전 배포되어 있어야 합니다.
2. **3단계 작업 경계:**
   - 교사용 브라우저 가입 화면/신청 접수 API(`POST /api/essay/join-requests`), 공개 가입 상태 조회(`POST /api/essay/join-requests/status`), 승인 후 비밀번호 설정 및 Auth 계정·교사 프로필·학교 소속 연동(`POST /api/essay/register`)은 계획서에 명시된 바와 같이 **3단계 이후의 구현 범위**이며 이번 2단계 작업에 포함되지 않았습니다.
3. **학교 구성원 디렉터리 경계:**
   - 학교 구성원 조회(`GET /api/admin/schools/{school_id}/members`)는 4단계(교사 소속 연결 및 디렉터리)에서 구현될 예정이며 현재는 명시적인 501 `NOT_IMPLEMENTED`를 반환합니다.

---

## 7. 독립 검수 보완 및 최종 재검증 (2026-10-22)

초기 독립 검수에서 확인된 페이지 커서 형식, 만료 신청 부분 갱신, 전체 조회 fallback, 페이지 계약 불일치를 보완했습니다.

- 네 목록(학교·초대 코드·가입 신청·감사 로그)은 기본 정렬 필드와 문서 ID를 함께 정렬·커서화하며, Google Firestore SDK의 실제 쿼리 직렬화 시험을 추가했습니다.
- 만료·누락·잘못된 형식의 신청 만료 시각은 승인 불가로 처리합니다. 만료 상태, 해당 신청의 이메일 색인 해제, 감사 기록을 하나의 Firestore 트랜잭션으로 확정한 다음 HTTP 409를 반환합니다. 이메일 색인이 다른 최신 신청을 가리키면 삭제하지 않습니다.
- 집계 count 호출에 실패할 경우 전체 문서를 내려받는 fallback을 제거하고, 명시적 503 오류를 반환합니다.
- 학교·신청·감사 목록의 사용하지 않는 `page` 입력/응답 필드를 제거하고, API 계약과 웹 타입을 `cursor` / `next_cursor` / `has_more` 형식에 맞췄습니다.
- 커서의 필터 지문은 필터 변경에 따른 재사용을 감지하지만 암호학적 서명은 아니므로, 관련 문서에서 위변조 방지 토큰이라는 표현을 제거했습니다.

### 재검증 결과

```text
Python API 단위/SDK 시험: 61 passed, 4 deselected (에뮬레이터 표시 시험), 1 warning
로컬 Firestore 에뮬레이터: test_live_demo_emulator_cursor_pagination_and_expiry_transaction 1 passed
웹 보안 시험: 통과
웹 TypeScript 검사 및 Vite 빌드: 통과
```

실 에뮬레이터 시험은 `demo-thinkgrow-admin`의 Firestore 에뮬레이터만 사용했습니다. 운영 Firebase, Cloud Run, 실제 학교 자료에는 접속하지 않았으며, 커밋·푸시·배포도 하지 않았습니다. 인증 에뮬레이터를 포함한 전체 기존 에뮬레이터 묶음은 이번 재검증에서 재실행하지 않았습니다.
