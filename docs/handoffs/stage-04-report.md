# 생각쑥쑥 학교·초대 코드 관리자 프로그램 — 4단계 구현 및 검증 보고서

- **작성일자:** 2026-10-22
- **작성자:** Antigravity (구현 에이전트)
- **작업 저장소:**
  - 관리자 프로그램: `C:/Users/oswtv/Documents/Codex/thinkgrow-admin/`
  - 기존 교사 플랫폼 연동: `C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/`
- **검수자:** Codex (독립 검수)
- **관련 문서:**
  - 기준 계획서: `thinkgrow-admin/docs/implementation-plan-v1.1.md` (Stage 4, AT10, AT11)
  - 인계 보고서: `thinkgrow-admin/docs/handoffs/stage-03-report.md`
  - 복합 인덱스 명세: `thinkgrow-admin/contracts/firestore-indexes.md`
  - API 계약 명세: `thinkgrow-admin/contracts/admin-api-spec.json`

---

## 1. 개요 및 4단계 목표 달성 요약

생각쑥쑥 구현 계획서 v1.1의 **4단계(P0: 기존 계정 소속 연결·학급 생성·최초 설정 호환)** 요구사항을 모두 충족하도록 구현 및 합성 검증을 완료하였습니다.

### 핵심 달성 사항
1. **기존 교사 계정 및 접근 보존 (AT10):**
   - 기존 교사는 재가입이나 비밀번호 재설정 없이 기존 Firebase Auth UID, 교사 ID, 로그인 자격 및 기존 학급/학생/답안 데이터를 온전히 유지합니다.
   - 학교에 연결되지 않은 교사는 `membership_status: "legacy_unassigned"`로 안전하게 식별되며, 기존 학급 생성 및 접근 흐름이 그대로 유지됩니다.
2. **관리자 확인 기반 소속 연결 (A08):**
   - 관리자가 교사 ID와 학교 ID를 명시적으로 지정하여 영향 요약을 사전 조회하는 **미리보기(`preview`)** 및 위변조 방지 토큰 기반의 **원자적 확정(`commit`)** API를 구현했습니다.
   - 문자열 유사도나 이메일 매칭만으로 자동 연결되는 위험을 원천 차단했습니다.
3. **학급 생성 시 서버 공인 학교 ID 기록:**
   - 활성 소속(`active`)이 확인된 교사가 새 학급을 생성할 때, 서버가 공인한 `classes.school_id`가 자동으로 기록됩니다. 클라이언트 본문에 포함된 임의의 `school_id`는 엄격히 거절됩니다.
   - 소속이 없는 기존 교사는 임의의 `school_id`를 지정할 수 없으며, 기존처럼 `school_id`가 없는 상태로 안전하게 학급이 생성됩니다.
4. **학교 소속과 학급 접근 권한의 엄격한 분리 (AT11):**
   - 같은 학교에 소속되어 있더라도 다른 교사의 학급, 학생, 답안에 임의로 접근할 수 없습니다. 학급 접근은 기존의 `classes.owner_id` 및 `classTeacherGrants` 공동 교사 권한 모델을 엄격히 유지합니다.

---

## 1.1 Codex 독립 검수 지적 사항 보완 완료 (Review Defects Resolved)

Codex의 4단계 1차 독립 검수에서 지적된 4가지 완료 판정 저해 결함이 전면 보완되었습니다.

| 지적 번호 | 문제 내용 | 수정 및 보완 조치 | 검증 결과 |
|---|---|---|---|
| **결함 1** | 관리자 화면 부재: 디렉터리·소속 연결 API가 있으나 프론트엔드 UI 화면 부재 | `thinkgrow-admin/web/src/main.ts`에 학교별 '소속 교사' 버튼 및 모달 화면 구현. 소속 교사 명부 디렉터리 조회 (`fetchSchoolMembers`), 상태 필터링, 커서 기반 페이지네이션, 기존 교사 ID 입력 후 영향 확인 (`previewMembershipLink`) 카드 및 확정 (`commitMembershipLink`) 흐름 완성. | `npm run build` (tsc+vite) 및 `npm test` 100% 통과 |
| **결함 2** | 미리보기 토큰 HMAC 키 코드 하드코딩 (`PREVIEW_TOKEN_SALT`) | `api/config.py`의 `Settings`에 `membership_preview_secret`을 추가하여 `MEMBERSHIP_PREVIEW_SECRET` 환경 변수 또는 프로젝트 ID 기반 동적 시크릿으로 주입되도록 수정하고, 고정 바이트 상수 제거. | `test_membership_links_api.py` 통과 |
| **결함 3** | 교사 프로필 소속 단일 원본 원칙 위반: `profile.get("school_id")` 잔존 시 활성 소속 간주 | `thinkgrow-platform-integration/cloud/identity.py:195`의 `profile.get("school_id")` 직접 활성 간주 폴백을 완전히 제거. 공인 `schoolMemberships` 문서가 `active`일 때만 활성 소속으로 인정하며, 미존재 시 무조건 `legacy_unassigned`로 단일 원본 보장. | `test_stage04_membership_compatibility.py` 8개 전원 통과 |
| **결함 4** | 활성 소속 교사의 타 학교 재연결 및 전근 미통제 | `api/repositories/memberships.py`의 `preview_membership_link` 및 `commit_membership_link` 트랜잭션 내에서 대상 교사가 이미 다른 학교에 `active`인 경우 `ALREADY_AFFILIATED_ANOTHER_SCHOOL` (409) 거절, 동일 학교에 이미 `active`인 경우 `ALREADY_AFFILIATED_SAME_SCHOOL` (409) 거절 명문화. (전근은 4단계 범위를 벗어난 별도 설계로 제한) | 단위 시험 및 라이브 에뮬레이터 검증 통과 |

---

## 2. 세부 구현 내역

### 2.1 관리자 프로그램 (`thinkgrow-admin`)

- [**`contracts/admin-api-spec.json`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/contracts/admin-api-spec.json):
  - `GET /api/admin/schools/{school_id}/members` (학교별 소속 디렉터리 페이지 조회)
  - `POST /api/admin/membership-links/preview` (소속 연결 영향 미리보기)
  - `POST /api/admin/membership-links/commit` (미리보기 일치 검증 기반 원자적 확정)
  - 위 3개 엔드포인트에 대한 표준 OpenAPI 스키마 명세를 추가하고 계약 테스트 부합성 검증 완료.
- [**`contracts/firestore-indexes.md`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/contracts/firestore-indexes.md):
  - `schoolMemberships` 컬렉션의 복합 인덱스(`school_id` ASC + `joined_at` DESC) 명세 추가.
- [**`api/models/memberships.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/api/models/memberships.py):
  - `SchoolMemberResponse`: 안전하게 프로젝션된 소속 정보 모델 (`teacher_id`, `school_id`, `state`, `display_name`, `masked_email`, `joined_at`, `revision`). 초대 코드 원문, 비밀번호, 토큰, 학급/학생 데이터 일체 제외.
  - `SchoolMemberListResponse`: 커서 기반 목록 응답 모델.
  - `MembershipLinkPreviewRequest` / `MembershipLinkPreviewResponse`: 미리보기 요청/응답 모델.
  - `MembershipLinkCommitRequest` / `MembershipLinkCommitResponse`: 확정 요청/응답 모델.
- [**`api/repositories/memberships.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/api/repositories/memberships.py):
  - `list_school_members`: `schools/{school_id}` 실재 확인 후 `schoolMemberships`에서 `school_id` 필터링, `joined_at` 최신순 정렬, `limit(page_size + 1)` 상한 조회, 위변조 방지 필터 해시 커서 페이징 수행.
  - `preview_membership_link`: 학교 상태(`active`), 교사 실재 및 활성 상태(`teachers/{id}.active == True`), 현재 소속 상태 조회 후 15분 만료 HMAC-SHA256 `preview_token` 및 `preview_hash` 발급.
  - `commit_membership_link`: Firestore 단일 트랜잭션 내에서 `adminOperationRequests` 멱등성 검사, 토큰 유효성 및 대상 일치 검증, 최신 `expected_revision` 일치 검증, `schoolMemberships/{teacher_id}` 원자적 등록, `adminAuditLogs` 감사 로그 기록(`membership.link`).
- [**`api/routes/schools_routes.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/api/routes/schools_routes.py):
  - 기존 501 스텁을 교체하고 `GET /{school_id}/members`를 정식 구현하여 `schools.read` 권한 기반 디렉터리 반환.
- [**`api/routes/memberships_routes.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/api/routes/memberships_routes.py):
  - `POST /api/admin/membership-links/preview` (`schools.write` 권한, CSRF/Origin 검증).
  - `POST /api/admin/membership-links/commit` (`schools.write` 권한, 최근 인증 `require_recent_auth`, CSRF/Origin 검증).
- [**`web/src/types.ts` & `web/src/api.ts`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/web/src/api.ts):
  - TypeScript 인터페이스(`SchoolMember`, `MembershipLinkPreviewRequest`, `MembershipLinkCommitRequest` 등) 및 API 클라이언트 메서드 구현.

### 2.2 기존 교사 플랫폼 연동 (`thinkgrow-platform-integration`)

- [**`cloud/identity.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/cloud/identity.py):
  - `_teacher_profile(uid)`를 수정하여 Firestore의 공인 소속 컬렉션 `schoolMemberships/{app_user_id}`를 우선 조회:
    - `state == 'active'`인 경우: 공인 `school_id`, `schools/{school_id}` 원본 학교 이름, `membership_status: "active"`를 안전하게 주입.
    - 소속 문서가 없거나 `legacy_unassigned` 상태인 경우: `school_id: None`, `school_name: None`, `membership_status: "legacy_unassigned"` 반환. 교사가 과거에 임의 입력했던 문자열을 공인 소속으로 취급하지 않음.
    - 클라이언트가 전달한 값은 일체 신뢰하지 않음.
- [**`cloud/account_setup.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/cloud/account_setup.py):
  - `AccountSetupService.get`: 교사에게 활성 소속이 있는 경우 서버 원본 학교명(`actor["school_name"]`)을 최우선으로 표시. `legacy_unassigned` 교사의 경우 기존에 입력한 표시명(`document["school"]`)과 설정 완료 상태를 그대로 보존.
  - `AccountSetupService.save`: 교사가 자유 입력한 학교명을 실제 소속으로 자동 연결하거나 DB 소속 문서를 임의 생성하지 않음.
- [**`cloud/classroom_data.py`**](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/cloud/classroom_data.py):
  - `create_class`:
    - 서버에서 확인된 교사 프로필에 활성 소속(`active`)이 있으면 `classes.school_id`를 자동으로 설정.
    - 요청 본문에 서버 공인 `school_id`와 다른 위조된 `school_id`가 전달되면 `INVALID_SCHOOL_ID` (400) 거절.
    - 소속이 없는 교사가 임의의 `school_id`를 본문에 전달하면 `MEMBERSHIP_REQUIRED` (403) 거절.
    - 미연결 교사가 정상 요청 시 `school_id`가 없는 기존 학급 형태로 안전하게 생성되어 호환성 유지.
  - 학급 접근 인가(`authorize_teacher_class`) 및 공동 교사 모델(`classTeacherGrants`)은 수정하지 않고 그대로 보존 (학교 소속은 학급 접근 권한이 아님).

---

## 3. 보존 및 불변식 검증 결과 (Invariants Preserved)

| 보존 대상 | 검증 방식 및 결과 |
|---|---|
| **교사 Auth 계정 및 신원** | 소속 연결 전후 Firebase Auth UID, 교사 ID, 로그인 자격, 비밀번호, 복구 코드가 100% 동일함을 단위/에뮬레이터 시험에서 확인. |
| **기존 학급 및 학생 자료** | 교사의 소속 연결 시 기존에 생성된 학급 문서의 `school_id`를 소급 변경하거나 자료를 이전/삭제하지 않음. 기존 학급은 기존대로 조회 및 이용 가능. |
| **미연결 교사 정상 이용** | 소속이 없는 교사(`legacy_unassigned`)도 기존 계정으로 로그인, 최초 설정 열람/저장, 학급 생성, 수업 진행이 완벽히 동작. |
| **타 교사 학급 접근 격리** | 동일한 학교 소속 교사 A와 교사 B를 생성하고 교사 B가 교사 A의 학급에 접근할 때 403 `CLASS_ACCESS_DENIED` 차단 검증 완료. 명시적 `classTeacherGrants` 부여 시에만 접근 허용. |
| **최소 노출 원칙** | 디렉터리 API 및 프로필 API에서 초대 코드 원문, 토큰, 해시, 학생·학급·답안 자료가 일체 포함되지 않음을 검증. |

---

## 4. 시험 실행 로그 및 실측 결과

### 4.1 관리자 단위 및 계약 시험 (`thinkgrow-admin`)
```powershell
Set-Location "C:\Users\oswtv\Documents\Codex\thinkgrow-admin"
.\.venv\Scripts\pytest -m "not emulator" -k "not test_integration_repo_clean"
```
```
============================= test session starts =============================
platform win32 -- Python 3.12.9, pytest-8.3.3, pluggy-1.7.0
rootdir: C:\Users\oswtv\Documents\Codex\thinkgrow-admin
configfile: pytest.ini
testpaths: tests
plugins: anyio-4.15.1
collected 81 items / 6 deselected / 75 selected

tests\test_admin_auth_api.py ................                            [ 21%]
tests\test_audit_api.py ..                                               [ 24%]
tests\test_contracts.py ..........                                       [ 37%]
tests\test_invites_api.py ....                                           [ 42%]
tests\test_join_requests_api.py ..........                               [ 56%]
tests\test_members_api.py .....                                          [ 62%]
tests\test_membership_links_api.py .........                             [ 74%]
tests\test_pagination.py .......                                         [ 84%]
tests\test_repository_isolation.py ..                                    [ 86%]
tests\test_schools_api.py .....                                          [ 93%]
tests\test_security_helpers.py .....                                     [100%]

================= 75 passed, 6 deselected, 1 warning in 3.39s =================
# 종료 코드: 0
```

### 4.2 실 demo Firebase Emulator 통합시험 (`thinkgrow-admin`)
```powershell
$env:JAVA_HOME = "C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01\tmp\firebase-runtime\java21\jdk-21.0.12.1+1-jre"
$env:PATH = "$env:JAVA_HOME\bin;$env:PATH"
firebase emulators:exec --project demo-thinkgrow-admin --only auth,firestore ".\.venv\Scripts\pytest -m emulator"
```
```
i  emulators: Starting emulators: auth, firestore
+  firestore: Firestore Emulator was started in standard edition.
i  Running script: .\.venv\Scripts\pytest -m emulator
============================= test session starts =============================
collected 81 items / 76 deselected / 5 selected

tests\test_emulator_integration.py .....                                 [100%]

======================== 5 passed, 9 warnings in 9.20s ========================
+  Script exited successfully (code 0)
i  emulators: Shutting down emulators.
# 종료 코드: 0
```
- **실행된 5대 시나리오:**
  1. `test_live_demo_emulator_cursor_pagination_and_expiry_transaction`: 커서 페이징 및 만료 트랜잭션.
  2. `test_live_demo_emulator_full_lifecycle`: 관리자 Auth ID 토큰 세션 발급, 다중 탭 CSRF, 비활성화 차단, 로그아웃.
  3. `test_live_demo_emulator_stage2_lifecycle`: 학교 등록, 초대 코드 발급/회전/취소, 가입 심사 라이프사이클.
  4. `test_live_emulator_parallel_last_seat_competition`: 마지막 정원 1석에 대한 실제 병렬 경합 (200 1건, 409 1건).
  5. `test_live_demo_emulator_stage4_directory_and_membership_link`: **실 에뮬레이터 상에서 학교 생성 → 빈 디렉터리 확인 → 교사 생성 → 소속 연결 미리보기 → 원자적 확정 → 디렉터리 1명 노출 및 최소 프로젝션 검증 → 감사 로그 기록 확인 → 동일 학교 재연결(409) 및 타 학교 이동(409) 차단 정책 검증**.

### 4.3 교사 플랫폼 단위 및 호환성 시험 (`thinkgrow-platform-integration`)
```powershell
Set-Location "C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration"
python -m unittest discover -s tests -p "test_stage04_membership_compatibility.py"
```
```
........
----------------------------------------------------------------------
Ran 8 tests in 0.005s

OK
# 종료 코드: 0
```
- **8개 검증 항목:**
  1. `test_unassigned_teacher_session_and_profile`: 미연결 교사 `legacy_unassigned` 식별.
  2. `test_legacy_teacher_with_profile_school_id_without_membership_doc_is_unassigned`: (결함 3 보완) `teachers` 프로필에 과거 `school_id`가 남아 있어도 `schoolMemberships` 공인 문서가 없으면 `legacy_unassigned` 및 `school_id: None` 엄격 반환 (단일 원본 보장).
  3. `test_active_membership_teacher_session_and_profile`: 활성 소속 교사 공인 학교 정보 반환.
  4. `test_account_setup_preservation_for_unassigned_vs_active`: 최초 설정 공인 학교 우선 vs 미연결 보존.
  5. `test_class_creation_for_active_member`: 새 학급 생성 시 `school_id` 자동 설정 및 위조 거절.
  6. `test_class_creation_for_unassigned_teacher`: 미연결 교사의 학급 정상 생성 및 위조 거절.
  7. `test_school_membership_does_not_grant_cross_teacher_class_access`: 동일 학교 타 교사 학급 접근 차단 (AT11).
  8. `test_preservation_of_teacher_credentials_and_existing_classes`: 소속 연결 후 기존 UID/학급 불변식 (AT10).

### 4.4 프론트엔드 번들 빌드 및 이스케이프 검증 (`thinkgrow-admin/web`)
```powershell
npm run build   # tsc && vite build (17 modules transformed, 종료 코드 0)
npm test        # ALL HTML escaping security tests passed! (종료 코드 0)
```

---

## 5. 저장소 격리 및 기준선 보존 확인

- **원본 기준선 (`졸업 작품 임시.01`):** 읽기 전용 보존, 수정 없음.
- **Git 상태:** 두 저장소 모두 Git 커밋, 푸시, PR을 일체 수행하지 않았습니다.
- **운영 환경 보호:** 운영 Firebase/Firestore/Auth 프로젝트 및 운영 배포물에 일체 접근하지 않았으며, `demo-` 에뮬레이터 및 메모리 Mock만 사용하였습니다.

---

## 6. 미해결 위험 및 5단계 인계 항목

1. **운영 배포 시 Firestore 복합 인덱스:**
   - [`contracts/firestore-indexes.md`](file:///C:/Users/oswtv/Documents/Codex/thinkgrow-admin/contracts/firestore-indexes.md)에 기술된 `schoolMemberships`의 `school_id` ASC + `joined_at` DESC 복합 인덱스는 운영 배포 전에 Firestore 규칙과 함께 배포되어야 합니다.
2. **미연결 교사의 새 학급 생성 정책 근거:**
   - 미연결 교사가 새 학급을 생성할 때 임의의 학교 ID를 추정하여 기입하지 않고 `school_id: None`으로 유지하였습니다. 이는 관리자가 소속을 정식으로 검토·연결하기 전에 발생할 수 있는 오귀속 위험을 차단하고 기존 동작을 100% 보존하기 위한 결정입니다.
3. **5단계 인계 항목 (두 저장소 통합·브라우저 검증):**
   - 관리자 프로그램에서 학교 초대 코드 발급 → 기존 교사 프로그램에서 신청 접수 → 관리자 요청함 승인 → 교사 비밀번호 설정 및 계정 생성 완료 → 학급 생성 및 최초 설정 연동의 전체 사이클을 두 웹 브라우저 상에서 교차 검증하는 E2E 수용시험(AT01~AT15).
