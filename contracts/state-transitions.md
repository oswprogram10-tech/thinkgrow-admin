# 생각쑥쑥 학교·초대 코드 관리 데이터 계약 및 상태 전이 규격서

- 문서 버전: 1.0 (계획서 v1.1 기준)
- 작성 일시: 2026-10-22
- 위치: `thinkgrow-admin/contracts/state-transitions.md`

---

## 1. 개요 및 설계 원칙

본 문서는 생각쑥쑥 학교·초대 코드 관리자 시스템(권고안 A)과 기존 서비스 간의 핵심 데이터 엔티티, 상태 전이 규칙, 정원 산정 공식 및 보안 제약 사항을 정의한다.

1. **승인 전 신원 미생성**: 가입 승인 요청 접수 단계(`pending`)에서는 Firebase Auth 계정, 교사 프로필(`teachers`), 학급(`classes`), 학교 소속(`schoolMemberships`)을 일체 생성하지 않는다. 비밀번호는 신청 데이터에 수집하거나 보관하지 않는다.
2. **다단계 검증 결합**: 최종 가입 완료는 `학교 ID` + `신청 ID` + `신청자 확인 키(applicant_key)` + `승인 버전(approval_revision)` + `일치하는 이메일`의 5중 결합 검증을 통과해야 한다.
3. **비밀값 보관 경계**:
   - 초대 코드 원문은 생성 응답에 1회만 제공하며, DB에는 단방향 해시(`token_hash`)만 보관한다.
   - 신청자 확인 키 원문은 브라우저 접수 결과에 1회만 제공하며, DB에는 단방향 해시(`applicant_key_hash`)만 보관한다.
   - 비밀번호, 세션 토큰, 원문 초대 코드, 신청자 확인 키는 목록 조회, 로그, URL query parameter에 포함하지 않는다.
4. **정원 산정의 엄밀성**:
   - `successful_uses`: 최종 가입이 완료된 교사 수
   - `reserved_uses`: 관리자에 의해 개별 승인되었으나 아직 가입 완료 전인 유효한 예약 좌석 수
   - 접수 신청(`pending`) 상태에서는 정원을 예약하지 않는다.
   - 승인 가능 조건: `successful_uses + reserved_uses < max_uses`

---

## 2. 가입 신청(Teacher Join Request) 상태 전이 표

수일간 대기할 수 있는 교사 가입 신청(`teacherJoinRequests`)의 상태 전이 규칙은 다음과 같다.

```mermaid
stateDiagram-v2
    [*] --> pending: 신청 접수 (코드 유효 확인, 정원 미예약)
    pending --> approved: 관리자 개별 승인 (정원 1석 예약: reserved_uses + 1)
    pending --> rejected: 관리자 반려 (공개 사유 기록, 정원 영향 없음)
    pending --> withdrawn: 신청자 본인 취소 (정원 영향 없음)
    pending --> expired: 심사 대기 만료 (기본 7일, 정원 영향 없음)

    approved --> completing: 교사 비밀번호 입력 후 가입 완료 개시 (단기 락)
    approved --> revoked: 관리자 승인 취소 (정원 1석 해제: reserved_uses - 1)
    approved --> withdrawn: 신청자 본인 취소 (정원 1석 해제: reserved_uses - 1)
    approved --> expired: 승인 유효기간 만료 (정원 1석 해제: reserved_uses - 1)

    completing --> completed: Auth/프로필/소속 확정 완료 (reserved_uses - 1, successful_uses + 1)
    completing --> approved: 일시적 장애 복구 후 재시도 허용 (단기 락 만료 복구)
    completing --> revoked: 관리자 개입 또는 폐기로 인한 승인 취소 (reserved_uses - 1)
    completing --> expired: 승인 유효기간 경과 (reserved_uses - 1)

    completed --> [*]
    rejected --> [*]
    withdrawn --> [*]
    expired --> [*]
    revoked --> [*]
```

> **상태 일치 주의 (R06)**: `teacherJoinRequests`의 유효 상태는 `[pending, approved, completing, completed, rejected, withdrawn, expired, revoked]` 8개로 엄격히 한정된다. `failed` 상태는 오직 단기 멱등 계정 생성 작업(`schoolSignupRequests`)에서만 사용되며, 장기 가입 신청(`teacherJoinRequests`)의 상태로 혼용되지 않는다. 단기 작업이 `failed`에 도달하면 가입 신청은 재시도 가능한 `approved`로 복귀하거나 만료/취소 처리된다.

### 2.1 상태 전이 상세 정의

| 시작 상태 | 목표 상태 | 트리거 및 실행 주체 | 정원(Capacity) 변화 | 선결 조건 및 동작 |
|---|---|---|---|---|
| `[*] (미존재)` | `pending` | 교사 가입 신청 제출 (교사 API) | 변화 없음 | 학교 상태 `active`, 초대 코드 상태 `active` 및 잔여 정원 존재 확인. Auth 계정 미생성. `applicant_key_hash` 저장. |
| `pending` | `approved` | 관리자 승인 (`join_requests.decide`) | `reserved_uses + 1` | `successful_uses + reserved_uses < max_uses` 확인 필수. `approval_revision` 부여, `approval_expires_at` 설정. |
| `pending` | `rejected` | 관리자 반려 (`join_requests.decide`) | 변화 없음 | `public_reason` 기록 (신청자 확인 가능). `internal_note` 분리 보관. |
| `pending` | `withdrawn` | 신청자 본인 취소 (교사 API) | 변화 없음 | `request_id` + 올바른 `applicant_key` 일치 확인. |
| `pending` | `expired` | 시스템 정리 스케줄러 | 변화 없음 | `request_expires_at < now` 도달 시 전이. |
| `approved` | `completing` | 교사 비밀번호 설정 및 가입 완료 호출 | 변화 없음 (이미 예약됨) | `approval_revision`, `applicant_key`, 만료 여부 확인. `schoolSignupRequests` 멱등 작업 잠금 생성. |
| `approved` | `revoked` | 관리자 승인 취소 (`join_requests.decide`) | `reserved_uses - 1` | 계정 생성이 시작되기 전(`completing` 이전)에만 가능. |
| `approved` | `withdrawn` | 신청자 본인 취소 (교사 API) | `reserved_uses - 1` | 계정 생성 시작 전에만 가능. |
| `approved` | `expired` | 시스템 정리 스케줄러 | `reserved_uses - 1` | `approval_expires_at < now` 도달 시 전이. |
| `completing` | `completed` | 계정 생성 트랜잭션 성공 | `reserved_uses - 1`<br>`successful_uses + 1` | Firebase Auth 생성 + `teachers` 생성 + `schoolMemberships` 생성이 단일 원자적 흐름으로 완료됨. |
| `completing` | `approved` | 일시 실패 정리 (잠금 해제) | 변화 없음 | Auth 생성 전 DB 장애 등으로 중단된 경우, 재시도를 위해 락을 해제하고 `approved` 복귀. |

---

## 3. 계정 생성 작업(`schoolSignupRequests`)과의 분리

수일간 대기하는 가입 신청(`teacherJoinRequests`)과 분리하여, 승인 후 수 초~수 분 동안만 실행되는 단기 트랜잭션 작업을 `schoolSignupRequests`로 분리 관리한다.

- **목적**: 네트워크 유실, Auth 생성 후 DB 쓰기 실패 시 고아 계정(orphan Auth UID) 발생 방지 및 멱등성 보장.
- **주요 필드**: `signup_request_id`, `join_request_id`, `approval_revision`, `auth_candidate_uid`, `processing_until`, `status`.
- **단기 작업 상태**:
  1. `processing`: 가입 완료 처리 중 (기본 10분 임차 락)
  2. `auth_created`: 사전 할당된 `auth_candidate_uid`로 Auth 계정 생성 성공
  3. `completed`: Firestore 프로필, 소속, 카운터 업데이트 완료
  4. `cleanup_pending`: 장애 발생 후 잔여 Auth 계정 정리 대기
  5. `failed`: 복구 불가 처리 완료

---

## 4. 관리자 세션(`adminSessions`) 및 인증 라이프사이클

```mermaid
sequenceDiagram
    autonumber
    actor Admin as 관리자 브라우저
    participant Host as Firebase Hosting
    participant API as ThinkGrow Admin API
    participant Auth as Firebase Auth
    participant FS as Firestore (adminUsers, adminSessions)

    Admin->>Auth: signInWithEmailAndPassword(email, password)
    Auth-->>Admin: ID Token 발급 (단기 JWT)
    Admin->>API: POST /api/admin/session (body: {id_token})
    Note over API: Origin 검증
    API->>Auth: verify_id_token(id_token, check_revoked=True)
    Auth-->>API: Decoded Token (uid, email, auth_time)
    API->>FS: GET adminUsers/{uid}
    FS-->>API: active: true, permissions: [...]
    Note over API: active 여부 및 권한 확인 (미등록/교사 거부)
    Note over API: 무작위 raw_session_token 및 raw_csrf_token 생성
    API->>FS: SET adminSessions/{session_hash} (purpose: admin, csrf_hash, expires_at)
    API-->>Admin: 200 OK + Set-Cookie: __session=<raw_session_token><br>Body: {admin, csrf_token} (Cache-Control: no-store)

    Admin->>API: POST /api/admin/* (Cookie: __session, Header: X-CSRF-Token)
    Note over API: 1. Origin 검증<br>2. __session 해시로 adminSessions 조회<br>3. purpose == "admin", revoked == false, 만료 확인<br>4. CSRF 토큰 해시 일치 확인<br>5. adminUsers/{uid}.active == true 확인
    API-->>Admin: 정상 응답

    Admin->>API: POST /api/admin/logout (Cookie: __session, Header: X-CSRF-Token)
    API->>FS: UPDATE adminSessions/{session_hash} (revoked: true)
    API-->>Admin: 200 OK + Clear-Cookie: __session
```

### 4.1 세션 보안 제약 요약
1. **쿠키 사양**:
   - 쿠키 명: `__session` (Firebase Hosting이 Cloud Run으로 프록시하는 유일한 쿠키)
   - 속성: `HttpOnly; Secure; SameSite=Strict; Path=/` (Domain 속성은 설정하지 않음으로써 Host-Only 유지)
2. **세션 목적 분리 (`purpose: admin`)**:
   - 동일 Firebase 프로젝트 내의 교사 또는 학생 세션 쿠키를 전달하더라도 `adminSessions`에 `purpose: admin`으로 등록된 유효한 세션 해시가 없으면 401로 차단한다.
3. **즉각적 권한 무효화**:
   - `adminUsers/{uid}.active`가 `false`로 변경되면, 이미 발급된 모든 세션은 다음 HTTP 요청 시 즉시 차단(403/401)된다.
4. **CSRF 방어**:
   - Hosting 환경에서는 커스텀 쿠키가 백엔드로 전달되지 않으므로, 세션 문서에 바인딩된 `csrf_hash`와 클라이언트가 `X-CSRF-Token` 헤더로 제출한 토큰의 해시를 서버에서 일치 검증한다.
