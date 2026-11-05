# 관리자 API·Hosting 운영 반영 (2026-11-06)

## 반영 내용

- 클릭 반응 개선(34389f0): 목록을 동시에 불러오고, 탭은 바로 그리며, 요청 중에는 진행 막대를 보인다. 서버는 Firebase 계정 조회를 30초 동안 재사용하고 마지막 사용 시각은 1분에 한 번만 기록한다.
- 유휴 자동 로그아웃과 서버 깨우기(ebb67af):
  - 15분 동안 조작이 없으면 화면과 서버 양쪽에서 세션을 끝낸다(`SESSION_IDLE_TIMEOUT_SECONDS`, 기본 900).
  - 로그인 뒤 최대 사용 시간은 1시간에서 8시간으로 늘었다(`SESSION_MAX_AGE_SECONDS`, 기본 28800).
  - 로그인 중에는 4분마다 `/api/health`를 불러 서버가 잠들지 않게 한다. 이 호출은 조작으로 치지 않는다.

## 관리자 API (`thinkgrow-admin-api`)

- 빌드 소스: 커밋된 `main` 4dabee8만 `git archive`로 추출했다.
- 이미지: `us-central1-docker.pkg.dev/schoolclassscorecheck/thinkgrowing/thinkgrow-admin-api@sha256:42678e57c75ff1508f7d44b14935267322bf165c4f9bd87242abb4bab6c4046b`
  - Cloud Build `4d72b518`, 빌드 계정 `think-grow-build-sa`
- 리비전: `thinkgrow-admin-api-00011-gej`
  - 트래픽 0%로 올린 상태에서 다음을 확인했다.
    - 환경 변수·비밀값 참조·서비스 계정·자원 제한·동시 요청 수가 `00009-piq`와 같다.
    - `/api/health` 200, 무인증 세션 요청 401.
  - 확인 뒤 트래픽 100%로 옮겼고 시험 태그를 지웠다.
- 운영 확인: 직접 주소와 Hosting 경유 `/api/health` 200(약 0.33초), Hosting 경유 무인증 세션 요청 401.
- 롤백: `gcloud run services update-traffic thinkgrow-admin-api --to-revisions thinkgrow-admin-api-00009-piq=100 --project schoolclassscorecheck --region us-central1`

## 관리자 Hosting (`thinkgrow-admin-schoolclassscorecheck`)

- 빌드 방식: `main` 4dabee8을 운영 `VITE_*` 설정으로 빌드했다.
- 출시: 2026-11-06 03:46, 화면 번들 `assets/index-BhAwertp.js`.
- 번들 확인:
  - `demo-` 설정이 없고 운영 공개 키가 들어 있다.
  - 유휴 로그아웃 문구가 들어 있다.
  - 소스맵이 없다(`.map` 주소는 앱 기본 HTML로 응답).

## 미확인

- 실제 운영자 계정으로 15분 유휴 로그아웃과 장시간 뒤 첫 클릭 속도는 아직 관찰하지 않았다.
