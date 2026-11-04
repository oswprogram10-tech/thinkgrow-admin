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

- 학교 관리자 지정 기능은 이 날짜에 커밋했지만 관리자 API·Hosting에는 아직 배포하지 않았다. 교사 API(`think-grow-api-00065-vtl`)는 이미 `/api/internal/schools/{school_id}/admin-status`를 호출하므로, 관리자 API에 이 경로를 배포해야 교사 쪽 학교 관리자 대시보드가 동작한다.
