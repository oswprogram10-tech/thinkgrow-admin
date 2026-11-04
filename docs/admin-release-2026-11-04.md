# 관리자 API·Hosting 운영 반영 (2026-11-04)

## 관리자 API (`thinkgrow-admin-api`)

- 반영 내용: FIX-ADM-01(만료된 가입 신청의 초대 정원 지연 정리), FIX-ADM-02(내부 API 시험 우회 조건 강화).
- 빌드 소스: 커밋된 `main` d2f7d9e만 `git archive`로 추출. 작업 폴더의 미커밋 파일은 포함하지 않았다.
- 이미지: `us-central1-docker.pkg.dev/schoolclassscorecheck/thinkgrowing/thinkgrow-admin-api@sha256:77cc21b7a69bb2013fc08eb90fa809d81b458d311222b220448c6dd218e90522` (Cloud Build `0271bd9f`, 빌드 계정 `think-grow-build-sa`).
- 배포: 새 리비전 `thinkgrow-admin-api-00006-xus`를 트래픽 0%로 올려 환경 변수·비밀값 참조·서비스 계정·자원 제한이 이전 `00003-soc`와 동일함을 확인했다. 그 뒤 트래픽 100%를 옮기고 시험 태그를 제거했다.
- 확인: 직접 주소와 관리자 Hosting 경유 `/api/health` 200, 인증 없는 내부 API 호출 401, 운영자 로그인 상태의 대시보드 표시.
- 미확인: FIX-ADM-01의 만료 정리는 승인·새 신청 시점에만 동작하므로 배포 시점에 실제 실행은 관찰하지 않았다.
- 롤백: `gcloud run services update-traffic thinkgrow-admin-api --to-revisions thinkgrow-admin-api-00003-soc=100`.

## 관리자 Hosting (`thinkgrow-admin-schoolclassscorecheck`)

- 운영 중이던 버전 `df186d7d321de3c5`는 당시 미커밋 화면(공지 대화상자)으로 배포되어 있었고 `assets/index-shKpfHy4.js.map`(약 900KB)을 공개하고 있었다.
- 커밋된 `main`으로 재빌드하면 공지 대화상자가 사라지므로, 같은 버전을 `.map` 파일만 제외해 복제한 `edc73042cc626211`을 출시했다(release `1793773434870000`). 화면 JS·CSS와 Hosting 설정은 동일하다.
- 첫 복제본 `142a6a66e25be925`는 제외 패턴이 적용되지 않아 출시하지 않았다.
- 롤백: Firebase 콘솔 Hosting 출시 기록에서 `df186d7d321de3c5`로 되돌린다.

## 남은 일

- (해결됨) 교사 API(`think-grow-api-00065-vtl`)가 호출하는 `/api/internal/schools/{school_id}/admin-status`가 관리자 API에 없어 학교 관리자 대시보드가 동작하지 않았다. 아래 오후 배포로 해결했다.

## 학교 관리자 지정 기능 운영 반영 (같은 날 오후)

- 관리자 API: `main` 8238355를 같은 방식(커밋 소스만 추출, `think-grow-build-sa`)으로 빌드한 `thinkgrow-admin-api@sha256:dba3f119f7d6bddfcc6f6e8ee593b6689f45b33e9b4dd4a604b1af078b66768d`를 리비전 `thinkgrow-admin-api-00009-piq`로 배포했다. 0% 트래픽 리비전에서 설정 동일성, `/api/health` 200, `admin-status` 무인증 401을 확인한 뒤 100%로 전환했다. 롤백 대상은 `00006-xus`.
- 관리자 Hosting: 학교 관리자 지정·공지 화면을 포함한 `main` 빌드를 배포했다. 소스맵은 없다.
  - **사고:** 첫 배포(`dea3d1545a402f24`)는 `VITE_*` 운영 설정 없이 빌드되어 데모 Firebase 설정·에뮬레이터 주소가 들어갔고, 운영자 신규 로그인이 `auth/network-request-failed`로 실패했다(약 15분). `edc73042cc626211`로 즉시 되돌린 뒤 운영 설정으로 다시 빌드해 배포했다(`index-CVNGQ0PM.js`).
  - **빌드 규칙:** 관리자 웹 운영 빌드에는 `VITE_APP_ENV=production`, `VITE_FIREBASE_PROJECT_ID=schoolclassscorecheck`, `VITE_FIREBASE_AUTH_DOMAIN=schoolclassscorecheck.firebaseapp.com`, `VITE_FIREBASE_API_KEY`(Hosting `/__/firebase/init.json`의 공개 웹 키)가 반드시 필요하다. 배포 전 번들에 `demo-api-key`·`demo-thinkgrow-admin`이 없는지 확인한다.
- 교사 Hosting: 연동 저장소의 `scripts/publish_school_admin_pages.py`로 `/school-admin.html`·`.css`·`.js` 세 파일만 추가했다. 홈 화면 링크는 별도 개편안이라 반영하지 않았으며, 학교 관리자는 `/school-admin.html`로 직접 접속한다.
- 합성 종단 간 검증(운영): 합성 학교 `sch_wB0tn-3ALuR50AHv`에 `@example.invalid` 계정으로 학교 관리자 지정 → 설정 링크 발급 → 비밀번호 설정·로그인 → 대시보드 표시 → 학교 보관 시 대시보드 차단 → 권한 해제 후 로그인 거부를 모두 확인했다. 감사 기록 6건(지정·해제 시작/성공, 학교 생성·수정)에 이메일 원문과 설정 링크는 없다.
- 남은 시험 자료: 보관된 합성 학교, 비활성화된 Firebase 계정 1개, 교사 서비스의 매핑·소속·학교 투영 문서. 삭제하지 않았다.
- 알려진 제한: 운영자 화면의 안내 문구가 가리키는 홈 하단 "학교 관리자 로그인" 링크와 학교 관리자 화면의 `/apps.html` 링크는 운영 교사 사이트에 아직 없다. 지정·보관·해제 확인 창(`confirm`)은 Claude 앱 내장 브라우저에서 표시되지 않으므로 일반 브라우저를 사용한다.
