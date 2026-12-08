# 관리자 서비스 배포 준비

## 학교 관리자 지정 연동 (로컬 구현, 미배포)

- 플랫폼 운영자는 학교 관리의 `학교 관리자`에서 별도 이메일로 학교 관리자를 지정하고 권한을 해제한다. 지정·해제에는 `schools.write`, 최근 인증과 CSRF·Origin 검사가 필요하다.
- 관리자 서비스는 기존 `TEACHER_DIRECTORY_URL`과 서비스 계정 설정으로 교사 API에 OIDC 요청을 보낸다. 교사 API는 기존 `THINKGROW_ADMIN_SERVICE_ACCOUNT_EMAIL`과 `THINKGROW_SERVICE_URL`로 호출자를 확인한다. 반대로 대시보드의 학교 상태 확인은 `THINKGROW_ADMIN_API_URL` 및 관리자 API의 `TEACHER_APP_SERVICE_ACCOUNT_EMAIL`·`ADMIN_SERVICE_AUDIENCE`를 사용한다.
- 비밀번호 설정 링크는 지정 결과 화면에만 보이고 운영자가 해당 학교 관리자에게 안전하게 전달한다. 감사 기록에는 이메일 해시와 관리자 ID만 남기며 링크는 남기지 않는다. 기존 다른 역할의 계정을 승격하지 않고, 해제된 이메일은 다시 지정할 수 없다.
- 관리자 API의 학교 상태 조회 경로를 먼저 배포한 뒤 교사 API·Hosting과 관리자 Hosting을 함께 배포해야 한다. 운영 반영 전 서비스 계정·URL·IAM을 확인하고 합성 계정으로 지정·로그인·학교 보관 차단·권한 해제·정리를 검증한다. 이 문서는 운영 배포 완료를 의미하지 않는다.

이 설정은 별도 관리자 Hosting 사이트와 `thinkgrow-admin-api` Cloud Run만 대상으로 한다. 교사 서비스의 기본 Hosting 사이트나 `think-grow-api`에는 배포하지 않는다.

## 구성 및 현재 운영 반영 상태 (2026-10-22)

**최신 결과:** 교사 Hosting `97adfeb39333b8b7` 및 교사 API `think-grow-api-00030-6rt`를 활성화했다. 실제 관리자 승인과 운영 사이트 가입·로그인·학교 연결, 직접/Hosting 양쪽 보호 경계 및 세션 철회까지 최종 검사 51개를 통과했다. 합성 Auth와 문서 14개 정리·부재 재조회도 완료했다. 아래 초기 배포·롤백·부분 완료 기록은 이전 진행 이력이며, 최신 근거는 연동 저장소의 `docs/school-signup-release-2026-10-22.md`와 `docs/live-school-signup-release-2026-10-22.json`이다. 관리자 API는 별도 서비스와 전용 DB 격리를 계속 유지한다. 이번 변경의 GitHub 커밋·푸시는 아직 하지 않았다.

- `firebase.json`의 Hosting deploy target은 `admin`이다.
- `/api/**`는 `us-central1`의 `thinkgrow-admin-api`로 전달한다.
- 정적 파일 공개 폴더는 `web/dist`다.
- `Dockerfile`은 API를 Python 3.12에서 비루트 사용자로 실행한다.
- `.firebaserc.example`은 구성 예시일 뿐, 실제 Hosting site ID를 등록하지 않는다.
- CI는 테스트와 이미지 빌드만 한다. 운영 배포나 인증 설정을 자동으로 실행하지 않는다.
- 관리자 API Cloud Run은 목록 정렬 보완을 포함한 `thinkgrow-admin-api-00003-soc`로 배포되었으며, 운영 환경은 `thinkgrow-school-registry` 전용 DB를 지정한다. 이미지 이외 설정과 DB 한정 IAM은 보존했다.
- 관리자 API의 Firestore 권한은 `projects/schoolclassscorecheck/databases/thinkgrow-school-registry`만 허용하는 IAM 조건으로 제한했다. 관리자 런타임 계정의 프로젝트 범위 무조건 `roles/datastore.user`는 제거했고, 교사 API 계정의 기존 권한은 유지했다.
- `MEMBERSHIP_PREVIEW_SECRET`은 Secret Manager의 `thinkgrow-admin-membership-preview` 버전 1로 연결했다. 서비스 health 응답은 기존·신규 Cloud Run 주소에서 HTTP 200이다.
- 관리자 Hosting은 `https://thinkgrow-admin-schoolclassscorecheck.web.app`에 배포되어 HTTP 200을 반환한다.
- 교사용 API의 새 이미지(`sha256:0a8e7914549b5d24e0e2519689c947fa0d66a1a2dcbc4ed57d0ed139434ccd01`, revision `think-grow-api-00029-ptb`)는 Cloud Run에 유지보수 모드로 배포되어 있다. 후보 직접 주소의 승인 가입 종단 간 검증은 통과했지만 Hosting 경유 검증이 남아, 실서비스 트래픽은 이전 활성 revision `think-grow-api-00027-q4s`에 유지했다.
- 교사용 Hosting 변경본은 잠시 배포했으나 새 API 검증이 완료되지 않아 이전 정상 버전(`0fda61965cc35c28`)으로 되돌렸다. 현재 교사 사이트와 `/ready` 모두 HTTP 200이다.
- 교사용 API에서 합성 형식의 존재하지 않는 학교 코드를 미리 확인한 결과 `can_signup=false`로 응답했다. 후속 시험에서 실제 신청·관리자 승인·계정 생성·로그인까지 후보 직접 주소로 확인했다. 실서비스 Hosting 경유 검증 완료를 뜻하지 않는다.
- 사용자가 지정한 기존 Firebase Auth 계정의 UID·이메일 일치, 이메일 인증 완료, 계정 활성 상태를 확인하고 전용 DB `adminUsers`에 최초 관리자 1개를 등록했다. 신규 문서만 생성하는 조건으로 등록하고 읽기 재검증했다. 권한은 `schools.read`, `schools.write`, `invites.issue`, `invites.revoke`, `join_requests.read`, `join_requests.decide`, `audit.read` 7개이며 `admin.manage`는 부여하지 않았다.

## 남은 배포 및 검증 작업

1. **완료:** Firebase CLI 재인증 후 관리자 Hosting만 배포했다. 교사 Hosting은 이 배포에서 제외했다.
2. **부분 완료:** 교사 API OIDC 설정과 후보 직접 주소의 합성 승인 가입 시험을 통과했다. 같은 이미지의 Hosting 경유 검증과 최종 활성화는 남아 있다.
3. **완료:** 관리자 전용 DB 지정·IAM 조건, 양쪽 서비스 계정·audience 설정을 확인했다. 이전 교사 API revision을 활성 트래픽으로 복구했다.
4. **완료:** 사용자 지정 기존 Auth 계정의 이메일 인증·최초 관리자 등록·사용자 직접 로그인을 확인했다.
5. **부분 완료:** 실제 관리자 화면에서 합성 학교·초대·신청 승인 후 후보 직접 주소의 교사 가입·로그인·소속·정책 차단을 검증했다. 시험 Auth 계정과 정확한 ID의 문서 12개를 정리하고 읽기 재확인했다. 감사 기록은 보존했다. 현재 배포 도구의 구식 공통 초대코드 시험을 새 학교 승인 흐름에 맞게 고치고, 같은 immutable image를 Hosting 경유로 재검증한 후에만 활성화한다.

이상의 부분 완료 항목은 초기 진행 기록이다. 이후 Hosting 경유 검증과 최종 활성화를 완료했으며, 현재 상태는 문서 상단 최신 결과를 우선한다. 최초 관리자 등록·학교 승인 가입·시험 자료 정리가 완료됐고 실제 학교 운영 데이터의 생성이나 학교 정책 승인을 대신하지 않았다.

## 이메일 인증 화면 추가 (2026-10-22)

관리자 로그인 화면에 `이메일 인증 메일 보내기 / 재전송` 링크를 추가했다. 교사 사이트의 `https://schoolclassscorecheck.web.app/email-verification.html`에서 본인 이메일·비밀번호로 인증 메일을 보내고 인증 상태를 확인한다. 관리자 명부 등록 없이 본인 인증만 가능하며 관리자 권한이나 가입 승인 상태는 변경하지 않는다.

관리자 Hosting 버전은 `2a782be2fe9c9a30`, 교사 Hosting의 제한 변경 버전은 `30917df2634cbf32`다. 이번 정적 화면 배포는 기존 Cloud Run과 학교 가입 승인 흐름의 미활성 상태를 유지했다. TypeScript 운영 빌드와 공개 파일 내용 일치를 확인했다. 계정 사용자의 인증 링크 클릭 후 운영 Auth의 `emailVerified=true`를 확인했고 초기 관리자 등록을 완료했다. 이후 관리자 직접 로그인과 후보 직접 주소의 승인 가입 종단 간 시험을 통과했으며 Hosting 경유 검증은 남아 있다.

## thinkgrow.kr 도메인 전환 (D-5, 2026-12-08 준비, 미배포)

전체 계획은 저장소 밖 `D:\ThinkGrow-Work\domain-plan-2026-12-08.md`. 관리자 Hosting 사이트 `thinkgrow-admin-schoolclassscorecheck`에는 `admin.thinkgrow.kr`이 연결되어 있다(D-1).

코드(브랜치 `task/DOMAIN-D5`):
- `web/index.html`: 옛 주소(`thinkgrow-admin-schoolclassscorecheck.web.app`·`.firebaseapp.com`)로 열면 같은 경로의 `https://admin.thinkgrow.kr`로 넘긴다. 앱 스크립트보다 먼저 실행된다.
- `web/src/main.ts`: 로그인 화면의 이메일 인증 링크를 `https://thinkgrow.kr/email-verification.html`로.
- 시험: `web/test-domain-redirect.mjs`(`npm test`에 포함), `tests/test_admin_auth_api.py`의 운영 허용 주소 시험.

운영 설정(배포 때, 사용자 승인 후):
1. **Hosting보다 먼저** API 허용 주소에 새 주소를 더한다. 옛 주소는 남긴다(넘기기 전에 열린 화면과 롤백 대비).
   `gcloud run services update thinkgrow-admin-api --project schoolclassscorecheck --region us-central1 --update-env-vars "^@^ALLOWED_ORIGINS=https://admin.thinkgrow.kr,https://thinkgrow-admin-schoolclassscorecheck.web.app"`
   (`^@^`는 값 안의 쉼표를 구분자로 쓰지 않게 하는 gcloud 표기. `--update-env-vars`는 다른 변수·비밀 참조를 그대로 둔다.) 바꾸기 전 지금 리비전 이름과 `ALLOWED_ORIGINS` 값만 골라 적어 둔다.
2. `web`에서 `npm run build` → 관리자 Hosting만 배포(`firebase deploy --only hosting:admin`).
3. 확인: `https://admin.thinkgrow.kr` 로그인·저장 한 번, 옛 주소가 새 주소로 넘어감, 이메일 인증 링크가 `thinkgrow.kr`에서 열림. 로그인 쿠키(`__session`)는 주소별이라 새 주소에서 한 번 다시 로그인한다.
4. 되돌리기: 관리자 Hosting을 직전 버전으로 롤백. API 허용 주소는 옛 주소를 포함하므로 그대로 둬도 된다.
- `VITE_FIREBASE_AUTH_DOMAIN`(`schoolclassscorecheck.firebaseapp.com`)은 그대로 둔다. Firebase 승인된 도메인에 `admin.thinkgrow.kr`은 D-1에서 추가했다.
- 한두 달 뒤(D-7) `ALLOWED_ORIGINS`에서 옛 주소를 뺀다.
