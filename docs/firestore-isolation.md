# Firestore 학교 관리 데이터 격리

> 최종 갱신: 2026-10-22 한국 시각 19:06. 전용 DB/IAM 경계를 유지한 상태로 실제 관리자 승인·운영 교사 가입·로그인·학교 연결을 검증했다. 직접/Hosting 주소의 최종 운영 검사 51개와 합성 Auth·문서 14개 정리 확인을 통과했다. 교사 트래픽은 `think-grow-api-00030-6rt` 100%, Hosting은 `97adfeb39333b8b7`이다. 아래 초기 미활성·롤백 기록은 보존된 진행 이력이다. 연동 저장소 `docs/school-signup-release-2026-10-22.md`와 성공 결과 JSON을 최신 근거로 사용한다.

## 선택한 구조

기존 `schoolclassscorecheck` 프로젝트의 기본 Firestore 데이터베이스는 교사·학급·학생·수업 자료가 계속 사용하는 영역으로 둡니다. 학교 관리 데이터는 별도 데이터베이스 `thinkgrow-school-registry`에 저장하고, 관리자 API의 운영 서비스 계정에는 이 데이터베이스에 한정된 Firestore 권한만 부여합니다.

교사용 앱은 브라우저에서 관리자 데이터베이스에 직접 접속하지 않습니다. 학교 초대 코드 확인, 가입 신청, 승인 상태 조회·취소·완료, 기존 교사 상태 확인은 서버 간 OIDC 인증을 거치는 제한된 API로 처리합니다. 관리자 API는 기존 교사 프로필 조회에 필요한 최소 결과만 교사용 API에서 받으며, 학생·학급·평가 자료를 요청하거나 저장하지 않습니다.

## 학교 관리 DB에 둘 자료

- `schools`, `schoolInvites`
- `teacherJoinRequests`, `teacherJoinRequestEmailIndex`, `schoolSignupRequests`
- `schoolMemberships` (학교 소속의 관리자 측 기준 레코드)
- `adminUsers`, `adminSessions`, `adminOperationRequests`, `adminAuditLogs`

교사 프로필과 학습 관련 컬렉션은 기존 기본 데이터베이스에 유지합니다. 교사 런타임의 소속 확인을 위해 기본 DB에는 교사 UID/프로필과 최소 학교 이름·활성 소속 투영만 기록하며, 초대 코드·가입 신청·관리자 감사 로그·가입 처리 작업은 복제하지 않습니다. 두 데이터베이스 간 쓰기는 Firestore 단일 트랜잭션으로 묶을 수 없으므로, 가입 완료는 관리자 DB의 멱등 처리 ID·상태·고정 Auth UID를 기준으로 재시도 가능한 사가 흐름으로 구성합니다.

## 운영 현황

- 2026-10-22 읽기 전용 집계 결과, 기본 데이터베이스의 위 학교 관리 컬렉션은 모두 0건이었습니다. 실제 문서 이전은 현재 필요하지 않습니다.
- `thinkgrow-school-registry`를 `us-central1`에 생성했고 삭제 보호를 켰습니다.
- 학교·초대·가입 요청·감사·소속 관련 복합 인덱스 11개가 모두 `READY`입니다.
- 관리자 API 로컬 코드는 전용 DB ID를 사용하고, 운영에서 `(default)`를 거부하도록 변경했습니다. Admin SDK의 named database 지원을 위해 `firebase-admin`도 7.7.0으로 고정했습니다.
- 관리자 API의 기존 교사 확인 코드는 운영에서 기본 DB를 직접 읽지 않고, 교사용 API의 제한된 `/api/internal/admin/teachers/{teacher_id}`를 OIDC 인증으로 호출하도록 변경했습니다. 응답은 교사 ID·UID·이름·이메일·활성 여부만 포함하며 관리자 화면은 기존처럼 이메일을 마스킹합니다.
- 교사용 API는 토큰 audience와 허용된 관리자 서비스 계정 이메일을 검증하고, 교사 프로필·UID 매핑·Firebase Auth 계정이 모두 활성일 때만 제한된 결과를 반환하도록 구현했습니다.
- 관리자 API 운영 환경값은 `FIRESTORE_DATABASE_ID=thinkgrow-school-registry`, `TEACHER_DIRECTORY_URL=https://think-grow-api-hsadavgjkq-uc.a.run.app`, `TEACHER_DIRECTORY_SERVICE_ACCOUNT_EMAIL=thinkgrow-admin-api-sa@schoolclassscorecheck.iam.gserviceaccount.com`, `TEACHER_APP_SERVICE_ACCOUNT_EMAIL=think-grow-api-sa@schoolclassscorecheck.iam.gserviceaccount.com`, `ADMIN_SERVICE_AUDIENCE=https://thinkgrow-admin-api-hsadavgjkq-uc.a.run.app`입니다. 교사용 API에는 `THINKGROW_ADMIN_API_URL`, `THINKGROW_ADMIN_SERVICE_ACCOUNT_EMAIL=thinkgrow-admin-api-sa@schoolclassscorecheck.iam.gserviceaccount.com`, `THINKGROW_SERVICE_URL=https://think-grow-api-hsadavgjkq-uc.a.run.app`가 필요합니다.
- 2026-10-22 관리자 API 이미지를 `sha256:3ac4a12473356540061728d5a3184a1121a3193614a41d9f79f0376cefae757b`로 빌드해 Cloud Run revision `thinkgrow-admin-api-00002-k69`에 배포했습니다. 운영 설정은 `FIRESTORE_DATABASE_ID=thinkgrow-school-registry`이며, Secret Manager 버전 1을 `MEMBERSHIP_PREVIEW_SECRET`에 연결했습니다. 기존·신규 Cloud Run 주소에서 health가 HTTP 200으로 응답했습니다.
- 관리자 API 런타임 서비스 계정에는 `resource.name == 'projects/schoolclassscorecheck/databases/thinkgrow-school-registry'` IAM 조건이 있는 `roles/datastore.user`만 남겼습니다. 프로젝트 범위의 무조건 Firestore 역할은 관리자 계정에서만 회수했고, 교사 API 계정의 기존 역할은 그대로 두었습니다.
- 관리자 Hosting은 `https://thinkgrow-admin-schoolclassscorecheck.web.app`에 배포되어 HTTP 200을 반환합니다. 교사 Hosting 변경본도 배포했으나, 새 교사 API의 종단 간 검증을 통과하지 못해 이전 정상 Hosting 버전으로 롤백했습니다.
- 교사 Cloud Run 이미지 `sha256:0a8e7914549b5d24e0e2519689c947fa0d66a1a2dcbc4ed57d0ed139434ccd01`은 revision `think-grow-api-00029-ptb`로 유지보수 모드에 배포했습니다. 현재 실서비스 트래픽은 이전 활성 revision `think-grow-api-00027-q4s`에 100% 연결되어 있고 `/ready`는 HTTP 200입니다.
- 교사 API에서 합성 형식의 존재하지 않는 초대 코드를 조회했을 때 `can_signup=false`를 반환하여 OIDC 연동과 전용 DB의 제한된 조회를 확인했습니다. Firebase Auth 세션 폐기 합성 시험도 통과하고 정확한 시험 계정을 삭제했습니다.
- 사용자가 지정한 기존 Firebase Auth 계정의 UID·이메일 일치, 이메일 인증 완료, 계정 활성 상태를 확인하고 운영 `adminUsers`에 최초 관리자 1개를 등록했습니다. 전용 DB에 신규 문서만 생성하는 조건을 사용하고 읽기 재검증했습니다. 학교 조회·관리, 초대 발급·철회, 신청 조회·심사, 감사 조회의 7개 권한만 부여했고 `admin.manage`는 제외했습니다. 관리자 직접 로그인과 실제 학교·초대·신청 생성 및 관리자 승인·교사 가입의 운영 E2E는 아직 수행하지 않았습니다.
- 현재 배포 스크립트의 `verify-app`은 더 이상 사용하지 않는 공통 초대코드 등록 경로를 기대하므로 새 학교 승인 흐름 검증에 사용할 수 없습니다. 이를 올바른 신청·승인·완료 및 정리 흐름으로 갱신하고, 관리자 로그인 후 동일 이미지로 검증해야 활성화할 수 있습니다.
- 이번 운영 작업에서 실사용 학생·교사 자료를 쓰거나 이관하지 않았습니다. 인증·가입 흐름의 통합검증은 Firebase Auth/Firestore 에뮬레이터에서만 합성 자료로 수행하고 시험 자료를 정리했습니다.
- 2026-10-22 두 앱과 Firebase 에뮬레이터만 사용하는 브라우저 E2E에서 학교/코드 생성→교사 신청→관리자 승인→계정 생성·로그인→최초 설정→학급 생성 및 최소 교사 조회 경로가 통과했습니다. 합성 자료만 사용했고 시험 종료 때 생성한 문서와 계정을 정리했습니다. 관리자 레지스트리 자료와 기본 교사 DB의 분리 확인도 통과했습니다.
- 추가 데이터베이스는 프로젝트의 기존 기본 DB 무료 할당량을 공유하지 않습니다. 실제 읽기·쓰기·저장 사용량은 별도 청구될 수 있습니다.

## 전환 순서와 안전 조건

1. 새 DB 인덱스 11개의 상태가 모두 `READY`인지 확인합니다.
2. **완료:** 관리자 API를 전용 DB와 Secret Manager 설정으로 배포하고 health를 확인했습니다.
3. **완료:** 관리자 서비스 계정의 프로젝트 범위 무조건 Firestore 역할을 회수하고 새 DB 이름만 허용하는 IAM 조건을 적용했습니다.
4. **부분 완료:** 교사용 API OIDC 경로를 유지보수 revision으로 배포하고 존재하지 않는 합성 초대 코드로 연결을 확인했습니다. 새 Hosting/API 트래픽은 종단 간 승인 검증 전까지 활성화하지 않습니다.
5. **완료:** 관리자 Hosting 전용 사이트에 배포했습니다. 교사용 Hosting은 이전 정상 버전으로 복구했습니다.
6. **부분 완료:** 초기 관리자 등록·사용자 직접 로그인과 후보 직접 주소의 승인된 합성 운영시험을 완료했습니다. 실제 관리자 UI에서 학교·초대·신청 승인 후 교사 가입·로그인·소속·미확정 정책 차단을 검증했고, 시험 계정과 문서 12개를 정리했습니다. 관리자 API는 목록 정렬 보완 revision `thinkgrow-admin-api-00003-soc`로 업데이트했습니다. 위 운영 현황의 초기 배포·시험 전 기록에 대한 후속 결과이며, `docs/admin-count-fix-2026-10-22.md`에 근거를 기록했습니다. `verify-app` 구식 가입 계약 보완과 Hosting 경유 검증이 끝난 뒤에만 새 교사 이미지를 활성화합니다.

전환 중 실패하면 관리자 서비스의 이전 이미지와 환경 설정으로 되돌릴 수 있습니다. 새 DB에 저장된 문서를 삭제하거나 기본 DB를 변경하는 롤백은 하지 않습니다. 운영 배포 및 IAM 경계 전환은 완료 표시 전까지 미완료 상태로 관리합니다.
