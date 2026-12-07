# 운영자 관리자 콘솔 화면 점검 (2026-12-07)

운영자용 관리자 콘솔(thinkgrow-admin, `web/`)의 모든 기능 화면을 기기 크기별로 찍고, 잘림·겹침·가로 스크롤·글자 크기·누를 영역·색 대비·일관성을 살폈습니다. **이번 작업은 캡처와 분석만** 했고 화면 코드는 바꾸지 않았습니다.

## 1. 한눈에 보기

가장 먼저 손볼 만한 것 다섯 가지:

1. **게임 검토 창에서 파일 목록과 시작 파일 미리보기가 거의 보이지 않습니다.** 창 안 내용이 길면 두 칸이 높이 0 가까이로 눌립니다. 검토자가 무엇을 승인하는지 확인할 수 없는 기능 문제입니다. ([노트북](admin-console-screens-2026-12-07/31-game-review-detail-laptop.webp))
2. **태블릿(768px)에서 표의 오른쪽 열(상태·작업 버튼)이 잘려 보이지 않습니다.** 벽 종이 폭이 439px로 좁아서, 가입 요청 표(813px)·학교 표(887px)가 종이 안에서 옆으로 밀립니다. 폐기·초대 코드·더보기 버튼이 화면에 없습니다. ([가입 요청](admin-console-screens-2026-12-07/10-join-requests-tablet.webp), [초대 코드](admin-console-screens-2026-12-07/60-invites-tablet.webp))
3. **노트북(1280×800)에서 목록이 보이는 높이가 468px뿐입니다.** 3D 벽 종이 안에서만 스크롤되어 학교·가입 요청 목록이 4~5줄에서 잘리고, ~~목록이 길면 종이 위쪽에 약 70px의 빈 띠가 생깁니다.~~ *(정정: 이 빈 띠는 실제 화면에는 없고, 화면 없이 찍는 헤드리스 브라우저에서만 생기는 캡처 오류였습니다. 아래 "정정 (2026-12-07 추가)" 참고)* ([학교](admin-console-screens-2026-12-07/40-schools-laptop.webp), [초대 코드 발급 직후](admin-console-screens-2026-12-07/64-invite-one-time-code-stub-laptop.webp))
4. **되돌리기 어려운 동작 일부에 확인 대화상자가 없습니다.** 학교 신청 "승인"(학교 생성 + 학교 관리자 지정 + 메일 발송), 게임 "승인"(마켓 게시), 학교 "보관됨" 저장은 누르는 즉시 실행됩니다. 반면 초대 코드 폐기·관리자 지정·권한 해제·신청 반려에는 확인 창이 있어 일관성이 없습니다.
5. **소속 교사 창이 좁고 개발 용어가 많습니다.** 교사 ID·이름·날짜가 글자 단위로 쪼개져 줄바꿈되고, 명부가 2~3줄만 보입니다. "schoolMemberships", "4단계 호환", "rev", "legacy_unassigned" 같은 내부 용어가 그대로 나옵니다. ([노트북](admin-console-screens-2026-12-07/50-school-members-laptop.webp))

큰 화면(1920×1080)은 대체로 문제없고, 색 대비는 토큰 기준으로 모두 WCAG AA를 넘습니다. 누를 영역은 많은 버튼이 36px로 디자인 시스템 기준(44px)보다 작습니다.

## 2. 범위와 방법

- **실행 환경**: 로컬에서만 실행. 에뮬레이터 프로젝트 `demo-thinkgrow-admin`(Auth 9099, Firestore 8080), API `api/`(uvicorn 8000, `APP_ENV=development`), 웹 `web/`(Vite 5173, `VITE_FIREBASE_PROJECT_ID=demo-thinkgrow-admin`, Auth 에뮬레이터 주소). 운영 Firebase 설정·운영 사이트·실데이터에는 접속하지 않았고, 운영 빌드·배포도 하지 않았습니다.
- **합성 데이터**: 커밋하지 않는 임시 폴더의 시드 스크립트로 에뮬레이터에만 넣었습니다. 운영자 2명(전체 권한 `operator@example.invalid`, 조회 권한만 있는 `viewer@example.invalid`), 학교 6곳(정상 4·가입 일시 중단 1·보관 1, 아주 긴 이름 1곳 포함), 초대 코드 3개(사용 중·폐기됨), 교사 가입 요청 7건(대기·승인·반려·완료·승인 취소), 학교 등록 신청 4건(대기 3·반려 1), 소속 교사 6명(정상·중지·미배정), 감사 이력. 이메일은 모두 `example.invalid`입니다.
- **교사 서비스 대역**: 학교 관리자 목록과 게임 검토는 원래 교사 서비스(앱 저장소)를 부릅니다. 로컬에서는 `127.0.0.1:8091`에 합성 응답만 돌려주는 작은 가짜 서버를 두었고, 이 서버는 목록·상세 조회만 답하고 쓰기 요청은 모두 거부합니다.
- **확인 대화상자가 있는 동작**(반려, 관리자 지정, 권한 해제, 초대 코드 폐기)은 대화상자까지만 찍고 "취소"를 눌렀습니다.
- **동작 뒤 화면**(학교 신청 승인 뒤 설정 링크, 관리자 지정 뒤 링크, 초대 코드 발급 직후 원문 코드, 소속 연결 확정 뒤 교사 앱 반영 실패, 오류 상태)은 브라우저가 보낸 요청을 Playwright가 가로채 **가짜 응답**을 돌려주는 방식으로 찍었습니다. 서버에는 요청이 가지 않아 실제로 승인·발급·지정된 것은 없습니다. 사진 이름 끝의 `-stub`, 표의 "(가짜 응답)"이 이런 화면입니다. 링크·코드는 `SYNTHETIC-ONLY` 같은 가짜 값입니다.
- 실제로 서버까지 간 동작은 로컬 에뮬레이터 안의 "소속 연결 미리보기"(읽기)와 "교사 앱에 다시 반영"(개발 모드에서는 교사 서비스를 부르지 않고 감사 기록 한 줄만 남김) 두 가지입니다.
- **도구**: 이 환경에 설치된 Playwright + Chromium. 3D 관리실은 소프트웨어 WebGL(SwiftShader)로 그렸고, 2D 화면은 WebGL을 끈 브라우저로 따로 찍었습니다. 화면마다 가로 스크롤 여부, 화면 밖으로 나간 글자, 잘린 글자, 12px 미만 글자, 44px 미만 누를 영역을 스크립트로 쟀고 결과는 [`layout-metrics.json`](admin-console-screens-2026-12-07/layout-metrics.json)에 있습니다(대화상자 뒤에 가려진 요소도 함께 세므로 참고용입니다).
- **기기 크기**: 노트북 1280×800, 큰 화면 1920×1080, 태블릿 768×1024(터치), 휴대폰 390×844(터치). 모두 배율 1로 찍어 webp로 줄였습니다(176장, 약 4.6MB). 밝은 화면이 기본이고, 홈·학교·가입 요청 상세는 어두운 화면도 찍었습니다.
- **화면에 없는 기능**: 요청에 있던 "설정" 화면은 콘솔에 없습니다. 화면 설정은 머리글의 "어두운 화면/밝은 화면" 전환 버튼 하나뿐입니다. "활동 기록"은 "감사 이력" 방이 맡고 있습니다. 학교 관리자 화면(`school-admin.html`)은 앱 저장소 담당이라 다루지 않았습니다.
- 저장소 지침(익숙하지 않은 기능 구현 전 오픈소스 조사)은 이번에 구현이 없어 해당하지 않습니다. 디자인 수정 단계에서 새 구성 요소가 필요하면 그때 조사합니다.

## 3. 화면 목록 (기능별)

번호는 사진 파일 이름 앞자리입니다. 링크는 같은 화면의 기기 크기별 사진입니다(2D 화면은 노트북·휴대폰만).

| 기능 | 화면 | 사진 |
|---|---|---|
| 로그인 | 로그인 화면(빈 상태) | [노트북](admin-console-screens-2026-12-07/01-login-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/01-login-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/01-login-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/01-login-phone.webp) |
| 로그인 | 비밀번호 틀림 오류 | [노트북](admin-console-screens-2026-12-07/02-login-error-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/02-login-error-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/02-login-error-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/02-login-error-phone.webp) |
| 로그인 | 세션 만료 안내 대화상자 | [노트북](admin-console-screens-2026-12-07/80-session-expired-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/80-session-expired-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/80-session-expired-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/80-session-expired-phone.webp) |
| 첫 화면(3D 관리실) | 홈 벽: 처리할 일 판(밝은 화면) | [노트북](admin-console-screens-2026-12-07/03-home-3d-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/03-home-3d-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/03-home-3d-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/03-home-3d-phone.webp) |
| 첫 화면(3D 관리실) | 여러 방을 돈 뒤의 홈 | [노트북](admin-console-screens-2026-12-07/04-home-after-tour-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/04-home-after-tour-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/04-home-after-tour-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/04-home-after-tour-phone.webp) |
| 첫 화면(3D 관리실) | 홈(어두운 화면) | [노트북](admin-console-screens-2026-12-07/05-home-3d-dark-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/05-home-3d-dark-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/05-home-3d-dark-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/05-home-3d-dark-phone.webp) |
| 첫 화면(3D 관리실) | 권한이 적은 운영자(viewer)의 홈 | [노트북](admin-console-screens-2026-12-07/81-home-limited-permissions-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/81-home-limited-permissions-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/81-home-limited-permissions-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/81-home-limited-permissions-phone.webp) |
| 첫 화면(2D) | WebGL이 없을 때의 홈(2D) | [노트북](admin-console-screens-2026-12-07/90-home-2d-fallback-laptop.webp) · [휴대폰](admin-console-screens-2026-12-07/90-home-2d-fallback-phone.webp) |
| 가입 요청 | 교사 가입 요청 목록 | [노트북](admin-console-screens-2026-12-07/10-join-requests-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/10-join-requests-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/10-join-requests-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/10-join-requests-phone.webp) |
| 가입 요청 | 가입 요청 상세(보기 전용) 대화상자 | [노트북](admin-console-screens-2026-12-07/11-join-request-detail-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/11-join-request-detail-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/11-join-request-detail-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/11-join-request-detail-phone.webp) |
| 가입 요청 | 같은 화면(어두운 화면) | [노트북](admin-console-screens-2026-12-07/11-join-request-detail-dark-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/11-join-request-detail-dark-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/11-join-request-detail-dark-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/11-join-request-detail-dark-phone.webp) |
| 학교 신청 | 학교 등록 신청 목록(검토 대기) | [노트북](admin-console-screens-2026-12-07/20-school-applications-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/20-school-applications-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/20-school-applications-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/20-school-applications-phone.webp) |
| 학교 신청 | 행 더보기 메뉴(반려) | [노트북](admin-console-screens-2026-12-07/21-school-application-menu-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/21-school-application-menu-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/21-school-application-menu-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/21-school-application-menu-phone.webp) |
| 학교 신청 | 반려 확인 대화상자(사유 입력) | [노트북](admin-console-screens-2026-12-07/22-school-application-reject-confirm-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/22-school-application-reject-confirm-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/22-school-application-reject-confirm-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/22-school-application-reject-confirm-phone.webp) |
| 학교 신청 | 승인 뒤 설정 링크 안내(가짜 응답) | [노트북](admin-console-screens-2026-12-07/23-school-application-approved-link-stub-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/23-school-application-approved-link-stub-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/23-school-application-approved-link-stub-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/23-school-application-approved-link-stub-phone.webp) |
| 학교 신청 | 반려됨 목록 | [노트북](admin-console-screens-2026-12-07/24-school-applications-rejected-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/24-school-applications-rejected-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/24-school-applications-rejected-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/24-school-applications-rejected-phone.webp) |
| 학교 신청 | 빈 상태(승인됨 0건) | [노트북](admin-console-screens-2026-12-07/25-school-applications-empty-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/25-school-applications-empty-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/25-school-applications-empty-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/25-school-applications-empty-phone.webp) |
| 게임 검토 | 게임 제출물 목록 | [노트북](admin-console-screens-2026-12-07/30-game-reviews-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/30-game-reviews-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/30-game-reviews-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/30-game-reviews-phone.webp) |
| 게임 검토 | 게임 검토 상세 대화상자 | [노트북](admin-console-screens-2026-12-07/31-game-review-detail-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/31-game-review-detail-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/31-game-review-detail-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/31-game-review-detail-phone.webp) |
| 게임 검토 | 거절 사유 없이 거절 → 안내 | [노트북](admin-console-screens-2026-12-07/32-game-review-reason-required-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/32-game-review-reason-required-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/32-game-review-reason-required-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/32-game-review-reason-required-phone.webp) |
| 학교 | 학교 목록 | [노트북](admin-console-screens-2026-12-07/40-schools-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/40-schools-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/40-schools-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/40-schools-phone.webp) |
| 학교 | 학교 목록(어두운 화면) | [노트북](admin-console-screens-2026-12-07/40-schools-dark-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/40-schools-dark-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/40-schools-dark-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/40-schools-dark-phone.webp) |
| 학교 | 행 더보기 메뉴(정보 수정·소속 교사·학교 관리자) | [노트북](admin-console-screens-2026-12-07/41-school-row-menu-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/41-school-row-menu-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/41-school-row-menu-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/41-school-row-menu-phone.webp) |
| 학교 | 새 학교 등록 대화상자 | [노트북](admin-console-screens-2026-12-07/42-school-create-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/42-school-create-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/42-school-create-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/42-school-create-phone.webp) |
| 학교 | 학교 정보 수정(보관 포함) 대화상자 | [노트북](admin-console-screens-2026-12-07/43-school-edit-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/43-school-edit-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/43-school-edit-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/43-school-edit-phone.webp) |
| 학교 | 학교 목록(2D) | [노트북](admin-console-screens-2026-12-07/91-schools-2d-fallback-laptop.webp) · [휴대폰](admin-console-screens-2026-12-07/91-schools-2d-fallback-phone.webp) |
| 학교 관리자 | 학교 관리자 목록·지정 양식 | [노트북](admin-console-screens-2026-12-07/44-school-admins-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/44-school-admins-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/44-school-admins-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/44-school-admins-phone.webp) |
| 학교 관리자 | 관리자 지정 확인 대화상자 | [노트북](admin-console-screens-2026-12-07/45-school-admin-assign-confirm-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/45-school-admin-assign-confirm-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/45-school-admin-assign-confirm-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/45-school-admin-assign-confirm-phone.webp) |
| 학교 관리자 | 권한 해제(비활성화) 확인 대화상자 | [노트북](admin-console-screens-2026-12-07/46-school-admin-deactivate-confirm-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/46-school-admin-deactivate-confirm-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/46-school-admin-deactivate-confirm-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/46-school-admin-deactivate-confirm-phone.webp) |
| 학교 관리자 | 교사 서비스 연결 실패 오류(가짜 응답) | [노트북](admin-console-screens-2026-12-07/47-school-admins-error-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/47-school-admins-error-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/47-school-admins-error-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/47-school-admins-error-phone.webp) |
| 학교 관리자 | 지정 뒤 설정 메일·링크 안내(가짜 응답) | [노트북](admin-console-screens-2026-12-07/48-school-admin-setup-link-stub-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/48-school-admin-setup-link-stub-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/48-school-admin-setup-link-stub-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/48-school-admin-setup-link-stub-phone.webp) |
| 소속 교사·연결 | 소속 교사 명부와 기존 계정 연결 | [노트북](admin-console-screens-2026-12-07/50-school-members-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/50-school-members-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/50-school-members-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/50-school-members-phone.webp) |
| 소속 교사·연결 | 행 메뉴 "교사 앱에 다시 반영" | [노트북](admin-console-screens-2026-12-07/51-school-member-row-menu-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/51-school-member-row-menu-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/51-school-member-row-menu-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/51-school-member-row-menu-phone.webp) |
| 소속 교사·연결 | 소속 연결 미리보기 | [노트북](admin-console-screens-2026-12-07/52-membership-link-preview-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/52-membership-link-preview-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/52-membership-link-preview-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/52-membership-link-preview-phone.webp) |
| 소속 교사·연결 | 확정 후 교사 앱 반영 실패 → 다시 반영 버튼(가짜 응답) | [노트북](admin-console-screens-2026-12-07/53-membership-sync-failed-resync-button-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/53-membership-sync-failed-resync-button-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/53-membership-sync-failed-resync-button-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/53-membership-sync-failed-resync-button-phone.webp) |
| 소속 교사·연결 | 다시 반영 실패(가짜 응답) | [노트북](admin-console-screens-2026-12-07/54-membership-resync-error-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/54-membership-resync-error-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/54-membership-resync-error-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/54-membership-resync-error-phone.webp) |
| 소속 교사·연결 | 다시 반영 성공(로컬) | [노트북](admin-console-screens-2026-12-07/55-membership-resync-success-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/55-membership-resync-success-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/55-membership-resync-success-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/55-membership-resync-success-phone.webp) |
| 초대 코드 | 초대 코드 목록 | [노트북](admin-console-screens-2026-12-07/60-invites-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/60-invites-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/60-invites-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/60-invites-phone.webp) |
| 초대 코드 | 새 초대 코드 발급 대화상자 | [노트북](admin-console-screens-2026-12-07/61-invite-issue-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/61-invite-issue-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/61-invite-issue-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/61-invite-issue-phone.webp) |
| 초대 코드 | 폐기 확인 대화상자 | [노트북](admin-console-screens-2026-12-07/62-invite-revoke-confirm-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/62-invite-revoke-confirm-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/62-invite-revoke-confirm-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/62-invite-revoke-confirm-phone.webp) |
| 초대 코드 | 코드 회전(재발급) 대화상자 | [노트북](admin-console-screens-2026-12-07/63-invite-rotate-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/63-invite-rotate-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/63-invite-rotate-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/63-invite-rotate-phone.webp) |
| 초대 코드 | 발급 직후 1회 표시 코드(가짜 응답) | [노트북](admin-console-screens-2026-12-07/64-invite-one-time-code-stub-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/64-invite-one-time-code-stub-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/64-invite-one-time-code-stub-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/64-invite-one-time-code-stub-phone.webp) |
| 초대 코드 | 빈 상태(코드 없는 학교) | [노트북](admin-console-screens-2026-12-07/65-invites-empty-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/65-invites-empty-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/65-invites-empty-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/65-invites-empty-phone.webp) |
| 감사 이력(활동 기록) | 감사 이력 목록 | [노트북](admin-console-screens-2026-12-07/70-audit-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/70-audit-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/70-audit-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/70-audit-phone.webp) |
| 감사 이력(활동 기록) | 불러오기 실패 오류(가짜 응답) | [노트북](admin-console-screens-2026-12-07/71-audit-load-error-laptop.webp) · [큰 화면](admin-console-screens-2026-12-07/71-audit-load-error-desktop.webp) · [태블릿](admin-console-screens-2026-12-07/71-audit-load-error-tablet.webp) · [휴대폰](admin-console-screens-2026-12-07/71-audit-load-error-phone.webp) |

## 4. 기기 크기별 차이

로그인한 뒤의 화면은 3D 관리실(벽에 걸린 종이) 위에 실제 화면(종이 크기와 같은 HTML 판)을 겹쳐 보여 줍니다. 그래서 **쓸 수 있는 넓이가 화면 크기가 아니라 3D 종이 크기**로 정해집니다. 아래 수치는 가입 요청·학교·초대 코드·감사 이력 방에서 잰 값입니다.

| 기기 | 종이(작업 영역) 크기 | 화면 대비 | 표 | 아래 방 줄 | 판정 |
|---|---|---|---|---|---|
| 큰 화면 1920×1080 | 1491×649 | 폭 78%, 높이 60% | 모두 한 화면에 들어감 | 다 보임 | 좋음. 학교 6곳이 스크롤 없이 다 보임 |
| 노트북 1280×800 | 1074×468 | 폭 84%, 높이 **59%** | 폭은 맞음, 높이가 모자라 종이 안에서 세로 스크롤(학교 589/468, 감사 이력 1641/468) | 다 보임 | 쓸 수 있으나 답답함. 목록이 4~5줄에서 잘림 (위쪽 빈 띠는 캡처 오류였음) |
| 태블릿 768×1024 | **439**×644 | 폭 **57%** | 표가 종이보다 넓음(가입 요청 813, 학교 887, 감사 645, 게임 615 → 보이는 폭 387). 오른쪽 열이 가려짐 | 다 보임 | **쓰기 어려움**. 상태·작업 버튼을 옆으로 밀어야 보임. 옆으로 밀 수 있다는 표시도 없음 |
| 휴대폰 390×844 | 362×531 | 폭 93%, 높이 63% | 표가 카드로 바뀌어 폭은 맞음 | 678px 줄이 364px에 들어가 좌우로 밀어야 함 | 볼 수는 있음. 한 화면에 카드 1~2장, 방 줄 양 끝이 잘림 |

그 밖의 차이:

- **머리글**: 휴대폰에서는 이메일·"로컬" 표시가 사라지고 화면 전환·로그아웃이 아이콘 버튼(44×44)만 남습니다. 태블릿은 머리글 버튼이 꽉 차 거의 붙어 있습니다.
- **홈**: 노트북·큰 화면은 판 3장이 가로로, 태블릿·휴대폰은 세로로 매달립니다. 휴대폰·태블릿에서 아래쪽 작은 판(등록 학교·쓰는 초대 코드)의 글자는 읽기 어려울 만큼 작습니다(3D로 그린 글자라 확대해도 선명해지지 않음).
- **대화상자**: 노트북 이상은 폭 560px(소속 교사 창 820px). 휴대폰은 화면 폭에 맞지만 소속 교사 창의 입력칸 옆 "소속 연결 미리보기" 버튼이 화면 오른쪽 밖으로 나갑니다([사진](admin-console-screens-2026-12-07/50-school-members-phone.webp)).
- **2D 화면**(WebGL이 없을 때): 노트북에서 학교 6곳이 모두 보이고 제목·설명도 종이 안에 있어 3D보다 오히려 읽기 쉽습니다([사진](admin-console-screens-2026-12-07/91-schools-2d-fallback-laptop.webp)). 휴대폰 2D 홈은 아래 방 줄이 마지막 판을 덮습니다([사진](admin-console-screens-2026-12-07/90-home-2d-fallback-phone.webp)).
- **가로 스크롤**: 문서 전체가 옆으로 밀리는 경우는 어느 크기에서도 없었습니다. 옆으로 밀리는 것은 종이 안의 표(태블릿)와 아래 방 줄(휴대폰)뿐입니다.

## 5. 화면별 문제

### 로그인 ([사진](admin-console-screens-2026-12-07/01-login-laptop.webp))
- 왼쪽 위 이름은 "생각쑥쑥 관리자", 카드 제목은 "생각쑥쑥 관리실"로 다릅니다.
- 비밀번호가 틀리면 "Firebase: Error (auth/wrong-password)."가 그대로 나옵니다([사진](admin-console-screens-2026-12-07/02-login-error-laptop.webp)). 사람이 읽을 수 있는 문장이 필요합니다.
- "이메일 인증 메일 보내기 / 재전송" 링크는 높이 17px로 누르기 어렵고, 아래 설명 문단(3줄)이 운영자에게 필요한 내용인지 애매합니다.
- 입력칸 안내 글자(placeholder) `admin@thinkgrow.app`이 실제 값처럼 보일 수 있습니다.

### 첫 화면 · 3D 관리실 ([노트북](admin-console-screens-2026-12-07/03-home-3d-laptop.webp), [큰 화면](admin-console-screens-2026-12-07/03-home-3d-desktop.webp))
- "처리할 일 8건"과 판 3장은 한눈에 잘 들어옵니다. 좋은 점입니다.
- **"쓰는 초대 코드 0개"가 어느 학교 기준인지 표시가 없습니다.** 목록 맨 위 학교(코드 없음) 기준이라 0으로 보이고, 실제로 코드가 있는 학교가 있어도 0입니다. 오해하기 쉽습니다.
- 아래 작은 판의 "목록 보기 →" 글자는 노트북에서 약 8px 크기로 거의 읽히지 않습니다. 벽에 그린 부제("생각쑥쑥 · 오늘의 일", "새 학교 승인")도 연한 갈색 글자가 비슷한 색 벽 위에 있어 흐립니다.
- 어두운 화면으로 바꿔도 날짜 옆 문구가 "한낮" 그대로입니다(코드는 어두운 화면이면 "저녁"을 쓰도록 되어 있지만 홈을 다시 그리지 않음)([사진](admin-console-screens-2026-12-07/05-home-3d-dark-laptop.webp)).
- 조회 권한만 있는 운영자에게도 "처리할 일 6건"에 학교 신청 3건이 들어갑니다. 이 사람은 승인할 수 없습니다([사진](admin-console-screens-2026-12-07/81-home-limited-permissions-laptop.webp)).
- 좌우 화살표(벽 돌리기)와 아래 방 줄이 같은 일을 하는 두 가지 길입니다. 화살표가 표 옆에 떠 있어 표 위 버튼과 헷갈릴 수 있습니다.

### 방 공통 (가입 요청·학교 신청·게임 검토·학교·초대 코드·감사 이력)
- 방 제목은 3D 벽에 크게 그려지고 종이 안에는 없습니다. 그래서 종이 안 첫 줄이 설명 문장이고, 기본 버튼(예: "새 학교 등록")이 설명 줄 오른쪽에 붙습니다.
- ~~목록이 길면 3D 종이가 위로 늘어나는데 화면 판은 그대로라, 종이 위쪽 약 70px이 빈 띠로 남습니다(가입 요청·학교·감사 이력·초대 코드 발급 직후). 벽 부제도 이때 가려집니다.~~ *(정정: 이 빈 띠는 실제 화면에는 없고, 화면 없이 찍는 헤드리스 브라우저에서만 생기는 캡처 오류였습니다. 아래 "정정 (2026-12-07 추가)" 참고)*
- 종이 안에서만 스크롤되므로 표 머리행이 고정되지 않고, 스크롤하면 검색칸·필터도 함께 사라집니다.
- 목록 맨 아래 줄은 종이 아래 가장자리에서 반쯤 잘린 채 보입니다(노트북).
- 필터는 바꾼 뒤 "필터 적용"·"불러오기"·"검색"·"조회"를 눌러야 반영됩니다. 같은 역할의 버튼 이름이 방마다 4가지입니다.
- 아래 방 줄의 "가입 요청 3"처럼 숫자 배지는 잘 보입니다.

### 가입 요청 ([사진](admin-console-screens-2026-12-07/10-join-requests-laptop.webp))
- 버튼 이름이 **"심사하기"**지만 운영자는 보기만 할 수 있습니다(승인·반려는 학교 관리자 몫이라고 상세 창에 적혀 있음). 홈 판의 "교사 가입 심사"도 같은 문제입니다. "자세히 보기" 등이 맞습니다.
- 상세 창에 "현재 상태: pending (rev 1)", 접수 일시가 `2026-12-07T04:31:47.236890+00:00` 형식으로 나옵니다([사진](admin-console-screens-2026-12-07/11-join-request-detail-laptop.webp)). 목록은 "대기 중", "2026-12-07 04:31"로 보여 주는데 상세만 원래 값입니다.
- 목록 시각은 UTC인데 표시가 없습니다(감사 이력은 "일시 (UTC)"라고 적음).

### 학교 신청 ([사진](admin-console-screens-2026-12-07/20-school-applications-laptop.webp))
- **"승인"을 누르면 확인 없이 바로** 학교 생성·학교 관리자 지정·설정 메일 발송이 일어납니다. 반대로 덜 위험한 "반려"는 더보기 메뉴 안에 숨어 있고 확인 창이 있습니다.
- 승인 버튼은 테두리만 있는 작은 버튼(36px)이고, 이 방의 가장 중요한 행동인데도 눈에 덜 띕니다.
- 설명이 세 줄로 길고 "학교를 없애려면 학교 탭에서…" 같은 다른 방 안내가 섞여 있습니다.
- 승인 뒤 안내([사진](admin-console-screens-2026-12-07/23-school-application-approved-link-stub-laptop.webp))가 위쪽 떠 있는 알림과 종이 안 초록 상자로 **같은 내용이 두 번** 나옵니다. 떠 있는 알림이 벽 제목 "학교 신청"을 가립니다. 링크 칸에는 복사 버튼이 없습니다(초대 코드에는 있음).
- 빈 상태([사진](admin-console-screens-2026-12-07/25-school-applications-empty-laptop.webp))는 문장 한 줄뿐이라 종이 대부분이 비어 보입니다. 다른 방도 같습니다.

### 게임 검토 ([목록](admin-console-screens-2026-12-07/30-game-reviews-laptop.webp), [상세](admin-console-screens-2026-12-07/31-game-review-detail-laptop.webp))
- **파일 목록과 시작 파일 미리보기가 높이 0 가까이로 눌려 보이지 않습니다**(모든 크기). 원인: 대화상자 본문이 세로 flex(`.modal-body`, `max-height:75vh`)이고, 자체 스크롤이 있는 `.file-list`·`.code-preview`가 줄어들 수 있게 되어 있습니다. 같은 원인으로 소속 교사 표도 2~3줄로 눌립니다.
- "승인"(초록, 꽉 찬 폭)과 "거절"(빨강, 꽉 찬 폭)이 위아래로 붙어 있고, 승인은 확인 없이 바로 마켓 게시까지 됩니다. 거절 버튼은 창을 내려야 보입니다(노트북에서 "닫기" 줄 바로 위에서 잘림).
- 파일 크기 글자(`(2KB)`)가 10.7px입니다. SHA-256 값이 줄 가운데에서 쪼개집니다.
- 거절 사유 없이 거절을 누르면 입력칸 옆이 아니라 화면 가운데 "확인이 필요합니다" 창으로 알려 줍니다([사진](admin-console-screens-2026-12-07/32-game-review-reason-required-laptop.webp)).

### 학교 ([목록](admin-console-screens-2026-12-07/40-schools-laptop.webp), [메뉴](admin-console-screens-2026-12-07/41-school-row-menu-laptop.webp))
- 줄마다 초록 "초대 코드" 버튼이 있어 한 화면에 기본 버튼(채운 초록)이 7개입니다. "한 화면에 기본 버튼 하나" 원칙과 어긋나고, 정작 "새 학교 등록"은 이들과 같은 모양이라 묻힙니다.
- "작업" 머리말은 왼쪽, 버튼은 오른쪽 정렬이라 열이 어긋나 보입니다.
- 학교 ID(`sch_…`)가 학교 이름 아래 모든 줄에 나옵니다. 운영자에게 매번 필요한지 검토가 필요합니다.
- "정보 수정·소속 교사·학교 관리자"가 더보기(⋯) 안에 있어 학교 관리자 배정 같은 주요 기능을 찾기 어렵습니다.
- 수정 창([사진](admin-console-screens-2026-12-07/43-school-edit-laptop.webp))의 "운영 상태"에서 "보관됨"을 고르고 "저장 (rev 1 기준)"을 누르면 **확인 없이** 학교가 보관됩니다. "rev 1 기준", "정상 운영 (active)"처럼 내부 값이 보입니다.
- 더보기 메뉴는 스크롤이 조금만 일어나도 닫히도록 되어 있습니다(`row-menu.ts`). 종이 안을 스크롤한 직후 누르면 메뉴가 바로 닫히는 경우가 있었습니다(자동 클릭에서 재현, 사람 손으로는 드묾).

### 학교 관리자 배정·설정 메일 ([목록·양식](admin-console-screens-2026-12-07/44-school-admins-laptop.webp))
- 관리자 줄이 "이름 · 이메일 · 사용 중"을 한 줄 글로 이어 붙여 "사용 중"이 다음 줄로 넘어갑니다. 상태 배지(다른 화면처럼)가 아닙니다.
- **오류가 오류처럼 보이지 않습니다**([사진](admin-console-screens-2026-12-07/47-school-admins-error-laptop.webp)). 회색 일반 문장으로 나오고, 목록을 못 불러왔는데 "지정된 관리자가 없습니다."가 함께 나와 실제로 관리자가 없는 것처럼 읽힙니다. 지정 양식도 그대로 열려 있습니다.
- 지정 뒤 설정 링크([사진](admin-console-screens-2026-12-07/48-school-admin-setup-link-stub-laptop.webp))는 목록과 양식 사이에 끼어 있고 복사 버튼이 없습니다. 링크가 줄 중간에서 쪼개집니다.
- 지정·해제 확인 창([지정](admin-console-screens-2026-12-07/45-school-admin-assign-confirm-laptop.webp), [해제](admin-console-screens-2026-12-07/46-school-admin-deactivate-confirm-laptop.webp))은 문구가 분명하고 해제는 빨간 버튼이라 좋습니다.

### 소속 교사·기존 계정 연결·교사 앱에 다시 반영 ([명부](admin-console-screens-2026-12-07/50-school-members-laptop.webp))
- 명부 표가 약 2.5줄 높이로 눌려 있고, 노트북에서도 교사 ID(`teacher_synthetic_0`/`6`), 이름(`합성 교사`/`6`), 날짜(`2026-11-`/`13`)가 쪼개집니다. 창 폭 820px에 7열을 넣었기 때문입니다.
- 제목 "[학교] 소속 교사 명부 및 기존 계정 연결"이 길고, "소속 교사 명부 (schoolMemberships)", "기존 교사 계정 소속 연결 (4단계 호환)", "Teacher ID", "rev", 상태 필터의 "(active)/(suspended)/(legacy_unassigned)" 등 개발 용어가 많습니다.
- 미리보기 뒤 "소속 연결 확정" 버튼이 창 아래로 밀려 창을 스크롤해야 보입니다([사진](admin-console-screens-2026-12-07/52-membership-link-preview-laptop.webp)).
- 교사 앱 반영 실패 시([사진](admin-console-screens-2026-12-07/53-membership-sync-failed-resync-button-laptop.webp)) 빨간 오류 줄과 오른쪽 끝의 초록 "교사 앱에 다시 반영" 버튼이 따로 떨어져 있어 어떤 교사 이야기인지 알기 어렵습니다. 다시 반영에 실패해도([사진](admin-console-screens-2026-12-07/54-membership-resync-error-laptop.webp)) 같은 문구가 반복됩니다.
- "교사 앱에 다시 반영"은 정상 소속 줄의 더보기 메뉴 안에만 있습니다([사진](admin-console-screens-2026-12-07/51-school-member-row-menu-laptop.webp)). 기능이 하나뿐인 메뉴입니다.
- 성공 안내([사진](admin-console-screens-2026-12-07/55-membership-resync-success-laptop.webp))는 분명합니다.

### 초대 코드 ([목록](admin-console-screens-2026-12-07/60-invites-laptop.webp))
- 처음 들어오면 목록 맨 위 학교가 선택됩니다(학교 목록의 "초대 코드" 버튼으로 오면 그 학교). 홈 "쓰는 초대 코드" 판도 이 선택을 따릅니다.
- "(예약: 3석, 완료: 42석, 잔여: 55석)"이 작은 글자로 한 줄에 몰려 있습니다. "석"은 학교 맥락에서 어색합니다.
- 발급 창의 "최소 192비트 이상의 암호학적 엔트로피", 1회 표시 안내의 "보안 원칙(AT05)", 회전 창의 "폐기(revoked)"처럼 개발 문서 표현이 화면에 있습니다([발급](admin-console-screens-2026-12-07/61-invite-issue-laptop.webp), [회전](admin-console-screens-2026-12-07/63-invite-rotate-laptop.webp)).
- 발급 직후 원문 코드 상자([사진](admin-console-screens-2026-12-07/64-invite-one-time-code-stub-laptop.webp))는 경고색(연한 빨강) 배경이라 오류처럼 보입니다. 성공 + 주의 성격이니 다른 표현이 맞습니다.
- 폐기 확인 창([사진](admin-console-screens-2026-12-07/62-invite-revoke-confirm-laptop.webp))은 "되돌릴 수 없음" 머리말과 빨간 버튼으로 잘 되어 있습니다.

### 감사 이력 ([사진](admin-console-screens-2026-12-07/70-audit-laptop.webp))
- 동작 이름이 `membership.teacher_app_sync`, 결과가 `success/failure`, 변경 내용이 JSON 원문으로 나옵니다. 필터 목록에는 한국어 설명이 있는데 표에는 없습니다. 필터 목록에 학교 신청·학교 관리자·소속 연결·게임 검토 동작은 빠져 있습니다.
- 수행자 UID 10글자만 보여 주어 누가 했는지 알 수 없습니다(이메일이 더 유용).
- 동작 이름과 대상 ID가 글자 중간에서 쪼개져 줄 높이가 커집니다.
- 불러오기 실패 시([사진](admin-console-screens-2026-12-07/71-audit-load-error-laptop.webp)) "확인이 필요합니다" 창이 뜨고, 뒤에는 예전 목록이 그대로 남아 있어 최신인지 알 수 없습니다.

### 세션 만료 ([사진](admin-console-screens-2026-12-07/80-session-expired-laptop.webp))
- 로그인 화면 위에 "로그인이 필요합니다" 창이 뜹니다. 문구·버튼 모두 분명합니다.

## 6. 공통 문제

| 항목 | 내용 |
|---|---|
| 누를 영역 | 작은 버튼(`btn-sm`) 높이 36px, 더보기(⋯) 36×36, 선택 상자 40px, 상태 필터 32px, 로그인 화면 링크 17px. 디자인 시스템 기준 44px 미만입니다. 태블릿·휴대폰(터치)에서 특히 문제입니다. 아래 방 줄 단추는 기준을 넘습니다. |
| 글자 크기 | HTML 글자는 대부분 12px 이상입니다. 12px 미만은 게임 검토 창 파일 크기(10.7px)뿐입니다. 3D로 그린 글자(작은 판의 "목록 보기", 판 머리말 "교사 가입 심사")는 노트북에서 약 8~10px로 보입니다. ID·날짜에 고정폭 12px를 써 본문보다 작고 흐립니다. |
| 색 대비 | 토큰 조합은 모두 AA 이상입니다(밝은 화면 보조 글자/표면 5.85, 초록 버튼 글자 5.68, 경고 글자 5.82, 위험 5.53. 어두운 화면은 6.4 이상). 낮은 곳은 3D 벽 위 글자(벽 부제, 작은 판 하단 글자)로, 벽 무늬·햇빛 그림자 위에 놓여 대비가 일정하지 않습니다. 입력칸 테두리 `--adm-line-strong`/표면 3.05는 AA 비글자 기준(3:1)을 겨우 넘습니다. |
| 확인 단계 | 확인 창 있음: 신청 반려, 관리자 지정, 권한 해제, 초대 코드 폐기. 확인 창 없음: 학교 신청 승인, 게임 승인, 학교 보관(수정 창 저장), 게임 거절(사유만 확인). |
| 오류 표시 | 다섯 가지 방식이 섞여 있습니다: 로그인 카드 안 빨간 상자, 가운데 "확인이 필요합니다" 창, 대화상자 안 빨간 줄(소속 교사), 대화상자 안 회색 문장(학교 관리자), 떠 있는 초록 알림(성공). |
| 용어 | 내부 값이 그대로 보이는 곳: `pending`, `rev N`, `active`, `legacy_unassigned`, `schoolMemberships`, `success/failure`, 감사 동작 이름, JSON, ISO 시각, `Firebase: Error (...)`, "AT05", "4단계 호환". 같은 개념의 다른 이름: 관리자/관리실, 심사하기/보기, 필터 적용/불러오기/검색/조회, 폐기/종료됨/revoked. |
| 시간대 | 목록은 UTC 시각을 표시 없이 보여 주고, 감사 이력만 "(UTC)"라고 적습니다. 소속 연결 미리보기의 만료 시각도 UTC입니다. |
| 복사 | 초대 코드만 "코드 복사" 버튼이 있고, 학교 관리자 설정 링크(두 곳)에는 없습니다. |
| 빈 상태 | 모든 방이 표 안 한 줄 문장입니다. 다음에 할 일(예: "새 학교 등록") 안내가 없습니다. |

## 7. 개선 후보 (심각도 순)

**높음 — 기능을 쓰기 어렵거나 실수 위험**

1. 게임 검토 창의 파일 목록·미리보기가 눌리는 문제 고치기(대화상자 본문 안 스크롤 칸이 줄어들지 않게). 소속 교사 표 높이도 함께 해결됨.
2. 태블릿에서 표 오른쪽 열이 가려지는 문제: 종이 폭을 넓히거나, 700px 이하에서 쓰는 카드 배치를 태블릿까지 넓히거나, 3D 종이 대신 2D 판을 쓰기.
3. 학교 신청 승인·게임 승인·학교 보관에 확인 창 붙이기(다른 위험 동작과 같은 방식).
4. 학교 관리자 목록 오류를 빨간 오류 상자로 바꾸고, 오류일 때 "지정된 관리자가 없습니다."와 지정 양식을 숨기기.
5. 노트북에서 작업 영역 높이 늘리기(종이를 크게, 또는 방에 들어가면 벽 제목 영역을 줄이기). ~~종이 위쪽 빈 띠 없애기~~(캡처 오류로 확인되어 할 일 없음).

**중간 — 이해·일관성**

6. 화면 문구에서 내부 용어 걷어내기(상태 한국어, rev·ID·JSON 숨기기 또는 "자세히"로 접기, Firebase 오류 문장 바꾸기, AT05·192비트·4단계 호환 삭제).
7. 가입 요청의 "심사하기" → "자세히 보기", 홈 판 머리말 정리(운영자는 보기만 함).
8. 홈 "쓰는 초대 코드" 판에 학교 이름 붙이기 또는 전체 학교 합계로 바꾸기. 권한 없는 일은 "처리할 일"에서 빼기.
9. 한 화면 기본 버튼 하나 원칙 맞추기: 학교 줄의 "초대 코드"를 보조 버튼으로, 학교 신청 "승인"을 이 방의 기본 버튼으로.
10. 누를 영역 44px 맞추기(작은 버튼·더보기·선택 상자·필터), 특히 태블릿·휴대폰.
11. 오류·성공 알림 방식 통일, 설정 링크에 복사 버튼, 승인 뒤 같은 안내 두 번 나오는 것 정리.
12. 소속 교사 창 다시 배치: 열 줄이기(ID·버전 숨김), 글자 쪼개짐 없애기, 확정 버튼이 미리보기 바로 아래 보이게, "다시 반영" 버튼을 해당 교사 줄 가까이에.
13. 감사 이력 사람이 읽는 형태로(동작 한국어 이름, 결과 배지 한국어, 수행자 이메일, 변경 내용 요약), 필터에 빠진 동작 추가.

**낮음 — 다듬기**

14. 필터 버튼 이름 통일 또는 바꾸면 바로 반영.
15. 시각 표시를 한국 시간으로 통일하거나 시간대 표기.
16. 휴대폰 아래 방 줄이 잘리는 문제(방 이름 줄이기, 두 줄 배치 등), 휴대폰 2D 홈에서 방 줄이 내용 덮는 문제.
17. 3D 벽 위 작은 글자(작은 판 하단, 벽 부제) 크기·대비 키우기.
18. 어두운 화면 전환 시 홈 "한낮/저녁" 문구 갱신, 로그인 화면의 "관리자/관리실" 이름 통일.
19. 빈 상태에 다음 행동 안내 넣기.
20. 표 "작업" 머리말 정렬 맞추기, 초대 코드 사용량 문구("석") 다듬기, 1회 표시 코드 상자 색을 경고색 대신 주의/성공 계열로.

## 8. 다시 찍는 방법

캡처에 쓴 시드·가짜 교사 서비스·Playwright 스크립트는 저장소에 넣지 않았습니다(작업 지시). 다시 찍을 때의 순서만 남깁니다.

1. `firebase emulators:start --project demo-thinkgrow-admin --only auth,firestore`(표준 입력을 닫고 백그라운드로, Java 21).
2. 에뮬레이터 주소와 `FIREBASE_PROJECT_ID=demo-thinkgrow-admin`, `APP_ENV=development`를 넣고 합성 데이터를 에뮬레이터에만 씀.
3. 학교 관리자·게임 검토 화면이 필요하면 `TEACHER_DIRECTORY_URL=http://127.0.0.1:<포트>`로 로컬 가짜 서버를 지정(개발 모드에서는 localhost http만 허용됨).
4. `uvicorn api.app:app --port 8000`, `web/`에서 `npm run dev`(`web/.env.local`에 demo 값과 `VITE_FIREBASE_AUTH_EMULATOR_URL`).
5. Playwright로 로그인 → 방마다 이동 → 대화상자는 확인 창까지만 → 동작 뒤 화면은 요청을 가로채 가짜 응답.

## 9. 고친 내용과 정정 (2026-12-07 추가)

사용자 요청으로 7장의 개선 후보 중 **1~3번(게임 검토 창 짓눌림, 태블릿 표 잘림, 노트북 높이)** 을 먼저 고쳤습니다. 3D 방 자체는 그대로 두고 종이 크기·벽 제목 위치만 바꿨습니다. 고친 뒤 화면은 [after-fix-1-3](admin-console-screens-2026-12-07/after-fix-1-3/) 폴더에 있습니다.

| 항목 | 전 | 후 |
| --- | --- | --- |
| 게임 검토 창 파일 목록·미리보기 | 높이 0 가까이로 짓눌려 거의 안 보임 | 내용 높이 그대로, 창 전체가 스크롤. 창은 맨 위(게임 정보)부터 보임 ([노트북](admin-console-screens-2026-12-07/after-fix-1-3/31-game-review-detail-laptop.webp)) |
| 소속 교사 창 표 | 2~3줄로 짓눌림 | 표 칸 높이 220px 유지 ([노트북](admin-console-screens-2026-12-07/after-fix-1-3/50-school-members-laptop.webp)) |
| 태블릿 768×1024 종이 | 439×644, 표 오른쪽 칸·버튼 잘림(학교 887/387) | 621×644, 종이가 좁으면 표를 카드로 바꿔 잘림 없음 ([가입 요청](admin-console-screens-2026-12-07/after-fix-1-3/10-join-requests-tablet.webp), [학교](admin-console-screens-2026-12-07/after-fix-1-3/40-schools-tablet.webp)) |
| 노트북 1280×800 종이 | 1074×468 | 1075×550 (+18%) |
| 큰 화면 1920×1080 종이 | 1491×649 | 1492×764 (+18%) |
| 휴대폰 390×844 | 362×531, 카드 | 변화 없음 |

- 카드로 바뀌는 기준을 화면 폭(700px)에서 **종이 폭(760px)** 으로 바꿨습니다. 그래서 3D가 없는 2D 화면에서도 태블릿 폭이면 카드로 보입니다([2D 태블릿](admin-console-screens-2026-12-07/after-fix-1-3/91-schools-2d-fallback-tablet.webp)).
- 노트북·큰 화면에서는 벽의 방 이름을 조금 작게(0.9→0.72배) 위로 올리고, 그만큼 종이를 위아래로 늘렸습니다.

**정정 — 종이 위쪽 빈 띠:** 1장 3번, 4장 표, 5장 "방 공통", 7장 5번에 적었던 "종이 위쪽 약 70px 빈 띠"는 실제 화면 문제가 아니었습니다. 화면 없이 찍는 헤드리스 Chrome에서 WebGL 캔버스 위에 스크롤되는 고정 판이 겹칠 때만 생기는 캡처 오류로, 실제 창을 띄운 Chrome(가상 디스플레이 xvfb)에서는 생기지 않음을 확인했습니다. 그래서 위 원래 스크린샷 중 노트북 목록 화면 일부에는 실제와 다른 띠가 찍혀 있습니다. 앞으로 다시 찍을 때는 `xvfb-run`으로 창을 띄운 Chrome(`headless: false`)을 쓰세요.

## 10. 방을 옮길 때 빈 공간이 보이던 문제 (2026-12-07 추가)

**원인:** 방을 옮기면 벽이 도는 0.8~1.1초 동안 종이 내용을 감추고, 도착한 뒤에 내용이 나타납니다. 이때 두 가지가 겹쳐 "빈 공간 → 늦은 로딩"처럼 보였습니다.

- 이전 방 내용이 0.28초에 걸쳐 서서히 사라져서, 돌아가는 벽 위로 잠깐 비쳐 보였습니다.
- 감사 이력·게임 검토·학교 신청에 처음 들어갈 때는 서버 응답을 다 받은 뒤에야 새 방을 그렸습니다. 그 사이 종이에는 이전 방 내용이 남아 있다가 뒤늦게 바뀌었고, 서버가 느리면 그만큼 더 오래 걸렸습니다.

**고친 것:**

- 이전 방 내용은 떠나는 순간 바로 감춥니다. 도착할 때 서서히 나타나는 것은 그대로입니다.
- 처음 들어가는 방도 기다리지 않고 바로 그립니다. 목록 자리에는 "목록을 불러오는 중입니다…"를 보이고, 응답이 오면 목록으로 바꿉니다([노트북](admin-console-screens-2026-12-07/after-fix-1-3/95-room-loading-laptop.webp), [태블릿](admin-console-screens-2026-12-07/after-fix-1-3/95-room-loading-tablet.webp)).
- 불러오기에 실패하면 "목록이 없습니다" 대신 "목록을 불러오지 못했습니다. 위의 "불러오기" 버튼을 눌러 다시 시도해 주세요."를 보입니다. 감사 이력에서는 "조회" 버튼입니다([태블릿](admin-console-screens-2026-12-07/after-fix-1-3/96-room-load-failed-tablet.webp)).
- 확인은 서버 응답을 일부러 1.5~4초 늦춰서 했습니다. 클릭 뒤 새 방 화면이 그려지기까지 약 26ms였고, 도는 동안 이전 방 내용은 보이지 않았습니다.

**그대로 둔 것:** 벽이 도는 시간, 도착 뒤 서서히 나타나는 0.28초, 방을 옮길 때마다 목록을 다시 받아오는 동작은 바꾸지 않았습니다(7장 밖 후보 "다·라").

## 11. 벽 도는 시간 줄이기·목록 다시 받지 않기 (2026-12-07 추가)

**다 — 더 빨리 보이게**

- 벽이 도는 시간을 줄였습니다. 옆 방은 0.82초에서 0.62초로, 반 바퀴(가장 먼 방)는 1.26초에서 1.0초 이하로 줄었습니다.
- 종이 내용은 벽이 다 멈춘 뒤가 아니라, 회전의 85%가 지난 시점부터 나타나기 시작합니다. 이때 남은 회전은 2% 미만이라 종이 위치는 거의 그대로이고, 위치는 멈출 자리 기준으로 계산합니다.
- 계산상(GPU가 있는 보통 PC) 클릭부터 내용이 다 보일 때까지 옆 방은 약 1.1초에서 0.8초로, 반 바퀴는 약 1.54초에서 1.1초로 줄었습니다.
- 이 작업 환경(소프트웨어로 3D를 그려 느림)에서 같은 방식으로 8번 옮겨 잰 평균은 1.63초에서 1.32초였습니다.

**라 — 바뀌지 않은 목록은 다시 받지 않기**

- 방을 옮길 때, 그 방에 필요한 목록을 1분 안에 받아 둔 적이 있으면 서버에 다시 묻지 않습니다. 이전에는 옮길 때마다 3~5건을 요청했고, 이제는 0건입니다.
- 무언가를 바꾼 뒤(승인·발급·보관 등), 필터·조회 버튼을 누를 때, 로그인할 때는 지금처럼 항상 새로 받습니다. 이때 다른 방의 "받아 둔 시각"도 모두 지워서, 바뀐 내용이 다른 방에 늦게 보이지 않게 했습니다.
- 그 대신 다른 사람이 한 변경(예: 교사의 새 가입 요청)은 방을 옮겨도 최대 1분 늦게 보일 수 있습니다. 바로 보려면 그 방의 필터·조회 버튼을 누르면 됩니다.

## 12. 한눈에 보기 4·5번 고침 (2026-12-07 추가)

**4 — 되돌리기 어려운 동작에 확인 창**

다른 위험 동작과 같은 확인 창을 붙였습니다. 취소하면 서버에 아무 요청도 가지 않음을 확인했습니다.

- 학교 신청 "승인": 학교가 새로 등록되고, 신청자(이름·이메일)가 학교 관리자로 지정되어 설정 메일을 받는다고 알립니다. ([노트북](admin-console-screens-2026-12-07/after-fix-1-3/100-school-app-approve-confirm-laptop.webp))
- 게임 "승인": "마켓 공개" 게임은 바로 마켓플레이스에 게시된다고 알리고, "비공개" 게임은 게시되지 않는다고 알립니다. ([노트북](admin-console-screens-2026-12-07/after-fix-1-3/101-game-approve-confirm-laptop.webp))
- 학교 정보 수정에서 "보관됨"으로 저장할 때: 새 가입과 초대 코드 발급이 막히고 자료는 남으며, 다시 되살릴 수 있다고 알립니다. 이미 보관된 학교를 다시 저장할 때는 묻지 않습니다. ([휴대폰](admin-console-screens-2026-12-07/after-fix-1-3/102-school-archive-confirm-phone.webp))

**5 — 소속 교사 창**

- "버전(rev)" 열을 없애고, 교사 식별자를 이름 아래 작은 글씨로 옮겨 열을 7개에서 5개로 줄였습니다. 이름·날짜·상태가 글자 단위로 쪼개지지 않습니다. ([노트북](admin-console-screens-2026-12-07/after-fix-1-3/103-school-members-laptop.webp))
- 내부 용어를 걷어냈습니다. "schoolMemberships", "4단계 호환", "rev", "active/suspended/legacy_unassigned" 대신 "정상 소속/소속 중지/미배정"을 씁니다. 제목은 "○○학교 소속 교사"로 줄였습니다.
- 연결 미리보기:
  - 유효 시간을 한국 시각으로 보입니다. 전에는 세계 표준시(UTC)였습니다.
  - 미리보기가 나오면 그 칸과 "소속 연결 확정" 버튼이 보이도록 창이 스스로 내려갑니다. 전에는 창이 맨 위로 돌아가 확정 버튼이 안 보였습니다.
- 휴대폰([목록](admin-console-screens-2026-12-07/after-fix-1-3/103-school-members-phone.webp), [미리보기](admin-console-screens-2026-12-07/after-fix-1-3/104-membership-link-preview-phone.webp)):
  - 좁은 대화상자에서는 명부가 카드 모양이 됩니다.
  - 목록이 따로 스크롤되지 않고 창과 함께 스크롤됩니다.
  - 미리보기 버튼이 잘리지 않습니다.
- 그대로 둔 것: 연결 확정 뒤 교사 앱 반영이 실패했을 때 나오는 "교사 앱에 다시 반영" 버튼 위치(7장 12번의 일부)는 바꾸지 않았습니다.

## 13. 내부 용어 걷어내기 (7장 6번, 2026-12-07 추가)

- **로그인 오류**: "Firebase: Error (auth/wrong-password)." 대신 "이메일 또는 비밀번호가 맞지 않습니다." 같은 문장이 나옵니다. 그 밖의 Firebase 오류(시도 너무 많음, 인터넷 끊김 등)도 한국어로 바꿨습니다. 입력칸 안내 글자 `admin@thinkgrow.app`는 "이메일 주소"로 바꿨습니다. ([사진](admin-console-screens-2026-12-07/after-fix-1-3/110-login-error-laptop.webp))
- **서버 오류 문장**: 서버가 영어 개발자 문장(예: "Revision conflict: current revision is 3, expected 2.")을 보내면 화면에는 한국어 안내가 나옵니다(예: "다른 곳에서 먼저 바뀌었습니다. 목록을 새로 불러온 뒤 다시 시도해 주세요."). 서버가 한국어로 보낸 문장은 그대로 씁니다. ([사진](admin-console-screens-2026-12-07/after-fix-1-3/113-conflict-message-laptop.webp))
- **가입 요청 상세**: "pending (rev 1)"과 `2026-12-07T04:31:47.236890+00:00` 대신, 목록과 같은 상태 배지와 "2026-12-07 04:31"을 씁니다. ([사진](admin-console-screens-2026-12-07/after-fix-1-3/111-join-request-detail-laptop.webp))
- **학교 정보 수정**: "정상 운영 (active)", "저장 (rev 1 기준)" 대신 "정상 운영", "저장"으로 바꿨습니다. ([사진](admin-console-screens-2026-12-07/after-fix-1-3/112-school-edit-laptop.webp))
- **초대 코드**: 바꾼 문구는 다음과 같습니다.
  - 발급 창의 "192비트 … 암호학적 엔트로피", 1회 표시 안내의 "보안 원칙(AT05) … 단방향 해시", 회전 창의 "폐기(revoked)"를 쉬운 문장으로 바꿨습니다.
  - 발급 창은 "추측하기 어려운 무작위 글자"로, 1회 표시 안내는 "알아볼 수 없는 형태로만 저장"으로 바꿨습니다.
- **게임 검토 창**: 패키지 SHA-256 값은 "기술 정보"로 접어 두었습니다. ([사진](admin-console-screens-2026-12-07/after-fix-1-3/114-game-review-tech-folded-laptop.webp))
- 그대로 둔 것:
  - 학교 목록 이름 아래의 학교 ID는 문의 대응에 쓸 수 있어 남겼습니다.
  - 감사 이력은 15장에서 따로 다룹니다.
- 새로 발견한 것: 로그인에 실패하면 이메일 칸도 비워집니다. 이번 범위 밖이라 고치지 않았습니다.

## 14. 누를 영역 44px (7장 10번, 2026-12-07 추가)

디자인 시스템(`docs/design/design-system.md`)의 "터치 대상은 44×44px 이상"에 맞췄습니다. **터치 화면(태블릿·휴대폰, 터치스크린 PC)에서만** 키웠습니다. 마우스 화면은 지금 크기를 유지해, 노트북에서 목록이 한눈에 더 많이 보이게 했습니다.

| 대상 | 전 | 터치 화면 후 |
| --- | --- | --- |
| 작은 버튼(필터 적용·검색·승인·초대 코드·새 학교 등록 등) | 36px | 44px |
| 더보기(⋯) | 36×36 | 44×44 |
| 선택 상자·검색칸 | 40px (소속 상태 필터 32px) | 44px |
| 더보기 메뉴 항목 | 40px | 44px |
| 로그인 화면 "이메일 인증 메일 보내기" 링크 | 17px | 44px |
| "기술 정보" 펼치기 | 32px | 44px |

- 태블릿·휴대폰에서 로그인, 6개 방, 각 방의 더보기 메뉴, 소속 교사·학교 관리자·학교 수정 창을 차례로 열어 쟀습니다. 44px보다 작은 것이 전에는 태블릿 23종·휴대폰 16종이었고, 지금은 0개입니다. ([태블릿 학교](admin-console-screens-2026-12-07/after-fix-1-3/120-schools-targets-tablet.webp), [휴대폰 학교 신청](admin-console-screens-2026-12-07/after-fix-1-3/121-school-applications-targets-phone.webp))
- 마우스 화면은 그대로입니다. 작은 버튼은 36px, 입력칸은 40px입니다. 디자인 시스템의 "입력칸 높이 44px 이상"과는 아직 4px 차이가 납니다. 노트북에서도 맞출지는 정하지 않았습니다.

## 15. 감사 이력 읽기 쉽게 (7장 13번, 2026-12-07 추가)

([노트북](admin-console-screens-2026-12-07/after-fix-1-3/130-audit-laptop.webp), [큰 화면](admin-console-screens-2026-12-07/after-fix-1-3/130-audit-desktop.webp), [휴대폰](admin-console-screens-2026-12-07/after-fix-1-3/130-audit-phone.webp), [원본 기록 펼침](admin-console-screens-2026-12-07/after-fix-1-3/131-audit-raw-open-laptop.webp))

| 칸 | 전 | 후 |
| --- | --- | --- |
| 동작 | `invites.issue` 같은 코드 | "초대 코드 발급" 같은 한국어 이름. 코드는 마우스를 올리면 보입니다. |
| 대상 | `school` + ID | "학교 · 가상숲초등학교" + 작은 글씨 ID |
| 수행자 | 운영자 uid 앞 8글자 | 운영자 이메일. 자동 처리는 "자동 처리 (기한 만료)"처럼 표시 |
| 결과 | `success` | "성공"·"실패"·"시작" 배지 |
| 바뀐 내용 | before/after JSON 전체 | "상태: 정상 → 보관됨", "최대 가입 정원: 30명" 같은 짧은 줄 |

- **필터**: 전에는 5가지 동작만 고를 수 있었습니다. 지금은 서버가 남기는 24가지 동작을 모두 고를 수 있습니다. 학교, 학교 신청, 학교 관리자, 초대 코드, 교사 가입, 소속 교사, 게임 검토로 묶었습니다. 이 24가지가 서버 코드와 어긋나지 않는지 단위 시험(`web/test-audit-words.mjs`)으로 확인합니다.
- **원본 기록**: ID처럼 말로 옮기지 않은 값이 있으면, 그 줄 아래 "원본 기록"을 펼쳐 JSON 원문을 볼 수 있습니다. 문의 대응용입니다. 개정 번호와 이메일 해시는 짧은 줄에 넣지 않았습니다.
- **수행자 이메일**: 서버(`/api/admin/audit-events`)가 한 페이지(최대 50건)에 나온 운영자마다 운영자 명부를 한 번씩 읽어 `admin_email`을 붙입니다. 자동 처리·학교 관리자 같은 운영자가 아닌 수행자는 읽지 않습니다. 기록 자체(Firestore 감사 문서)는 바꾸지 않았습니다. API 시험 2개를 더했습니다.
- **모르는 동작 코드**: 목록에 없는 코드는 "기타 작업"으로 보이고, 원래 코드는 마우스를 올리면 보입니다. 사진의 첫 줄 "기타 작업"은 제가 만든 시험용 합성 데이터의 오타(`school_admins.assign`) 때문입니다.
- **접힘 표시**: 터치 화면에서 44px로 키운 "기술 정보"·"원본 기록" 펼치기 줄은 기본 ▶ 표시가 사라졌습니다. 그래서 ▸ 표시를 직접 그려 모든 화면에서 보이게 했습니다.
- 그대로 둔 것:
  - 일시는 아직 UTC입니다(7장 15번은 하지 않음).
  - 학교 관리자 지정처럼 "시작" 기록과 "성공/실패" 기록이 두 줄로 남는 구조도 그대로입니다.

## 16. 남겨 두었던 것 마저 고침 (2026-12-07 추가)

13~15장에서 "고치지 않음"으로 적은 것을 차례로 고쳤습니다.

1. **로그인 실패 후 이메일이 지워지던 문제**: 오류를 보여 주려고 로그인 화면을 다시 그릴 때 입력값이 사라졌습니다. 지금은 실패한 이메일을 그대로 두고, 커서를 비밀번호 칸에 놓습니다. 로그인에 성공하면 이 기억은 지웁니다. 비밀번호는 기억하지 않습니다. ([사진](admin-console-screens-2026-12-07/after-fix-1-3/140-login-error-keeps-email-laptop.webp))
2. **휴대폰 초대 코드 화면의 학교 선택 상자가 넘치던 문제**: 선택 상자는 가장 긴 학교 이름만큼 넓어지려 합니다. 화면 폭을 넘지 않게 막았습니다. 휴대폰에서 443px이던 폭이 338px(화면 390px 안)이 됐고, 긴 이름은 상자 안에서 잘려 보입니다. ([사진](admin-console-screens-2026-12-07/after-fix-1-3/141-invites-select-phone.webp))
3. **노트북 입력칸 40px**: 디자인 시스템의 "입력칸 높이 44px 이상"에 맞춰 모든 화면에서 검색칸·선택 상자를 44px로 했습니다. 같은 줄의 작은 버튼(검색·조회)도 44px로 맞췄습니다. 소속 교사 창의 작은 상태 선택 상자도 44px입니다. ([사진](admin-console-screens-2026-12-07/after-fix-1-3/142-schools-laptop.webp))
4. **시각을 한국 시간으로 (7장 15번)**: 목록·상세·감사 이력·소속 연결 확정 시한을 모두 한국 시간으로 보입니다. 보는 컴퓨터의 시간대 설정과 상관없이 한국 시간입니다(미국 시간대로 설정한 브라우저에서도 확인). 감사 이력 머리글은 "일시 (한국 시간)"입니다. 날짜도 한국 날짜라서, 한국 시간 오전 9시 전에 만들어진 것은 전보다 하루 뒤 날짜로 보일 수 있습니다(이제 맞는 날짜입니다). ([사진](admin-console-screens-2026-12-07/after-fix-1-3/144-audit-kst-laptop.webp))
5. **학교 목록의 학교 ID**: 목록에서는 뺐습니다. 문의 대응에 필요하면 ⋯ → "정보 수정" 창 맨 위에서 볼 수 있고, 선택·복사할 수 있습니다(고칠 수는 없음). 창을 열면 커서는 학교명 칸에 놓입니다. 날짜 칸은 "2026-12-" / "08"처럼 두 줄로 갈라지지 않게 했습니다. ([목록](admin-console-screens-2026-12-07/after-fix-1-3/142-schools-laptop.webp), [수정 창](admin-console-screens-2026-12-07/after-fix-1-3/143-school-edit-id-laptop.webp))
6. **감사 이력의 "시작" 줄**: 같은 작업의 "성공/실패" 기록이 같은 화면에 있으면 "시작" 기록은 숨깁니다. 결과가 없는 "시작" 기록은 "시작만 기록됨"(주황)으로 남겨, 중간에 멈춘 작업을 알아볼 수 있게 했습니다. 서버의 기록 자체는 그대로입니다.
7. **실패하던 서버 시험 5개**: 에뮬레이터에 직접 붙는 시험들입니다. 실패 원인은 화면 코드가 아니라 시험 준비 방식이었습니다.
   - 서버 설정은 시험 프로그램이 처음 읽을 때 한 번 정해지는데, 시험이 그 뒤에 "시험 모드"를 켜서 반영되지 않았습니다.
   - 첫 시험은 에뮬레이터 주소를 정하기 전에 데이터베이스에 연결해, 실제 Google 주소로 가려다 막혔습니다. `demo-` 프로젝트라 실데이터는 없습니다.
   - 계정 상태를 30초 동안 기억하는 최근 변경 때문에, "계정 정지 직후 바로 막힘"을 기대하던 시험이 어긋났습니다.
   - 다른 시험이 쓴 가짜 데이터베이스·가짜 로그인 확인기가 끝난 뒤에도 남아 있었습니다.
   - 시험 쪽만 고쳤습니다. 각 시험 앞에서 에뮬레이터 주소와 시험 모드를 먼저 정하고 끝나면 되돌립니다. 정지 직후에는 30초 기억을 비웁니다. 가짜 객체는 시험이 끝나면 치웁니다. 서버 코드는 바꾸지 않았습니다.
   - 지금은 전체 169개 통과, 2개 건너뜀입니다. 에뮬레이터를 켜지 않은 CI에서는 전처럼 이 5개를 건너뜁니다.

## 17. 7장 나머지 고침 (2026-12-07 추가)

7장 개선 후보 중 남은 것을 번호 순서대로 고쳤습니다. 다시 확인해 보니 4번도 아직 안 되어 있어서 함께 고쳤습니다. 사진 경로는 `admin-console-screens-2026-12-07/after-fix-1-3/`입니다. 쓰기 동작(승인·저장·다시 반영)은 모두 가짜 응답으로 막고 찍었습니다.

**4번 · 학교 관리자 목록 오류** ([사진](admin-console-screens-2026-12-07/after-fix-1-3/162-school-admins-error-laptop.webp))
- 목록을 못 불러오면 빨간 오류 상자와 "다시 불러오기" 버튼만 보입니다.
- 이때 "지정된 관리자가 없습니다."와 지정 양식은 숨깁니다. 다시 불러오기에 성공하면 목록과 양식이 돌아옵니다.
- 설정 링크는 맨 위 초록 상자에 "링크 복사" 버튼과 함께 보입니다.

**7번 · 가입 요청 문구** ([사진](admin-console-screens-2026-12-07/after-fix-1-3/152-join-requests-laptop.webp))
- "심사하기"를 "자세히 보기"로, 열 머리말 "심사"를 "작업"으로 바꿨습니다.
- 홈 판 머리말은 "학교 관리자가 처리"입니다. 운영자는 보기만 한다는 뜻입니다.

**8번 · 홈 판과 "처리할 일"** ([운영자](admin-console-screens-2026-12-07/after-fix-1-3/150-home-laptop.webp), [보기 전용](admin-console-screens-2026-12-07/after-fix-1-3/155-home-viewer-laptop.webp))
- 초대 코드 판에 "○○학교 사용 중"을 붙였습니다. 이름이 길면 줄이고 "…"로 자릅니다.
- "처리할 일"에는 그 사람이 실제로 처리할 수 있는 것만 셉니다.
  - 학교 신청은 학교를 만들 권한이 있을 때, 게임 검토는 검토 권한이 있을 때만 셉니다.
  - 가입 요청은 학교 관리자가 처리하므로 빠졌습니다. 그래서 숫자가 전보다 작아집니다.
- 보기 전용 계정은 "처리할 일 0건"이고, 학교 신청 판에 "보기만 할 수 있음"이 보입니다.

**9번 · 기본 버튼 하나** ([사진](admin-console-screens-2026-12-07/after-fix-1-3/153-school-apps-laptop.webp))
- 학교 줄의 "초대 코드"는 보조 버튼으로, 학교 신청 "승인"은 기본 버튼(초록)으로 바꿨습니다.
- 학교 신청 방 설명을 두 문장으로 줄였습니다.

**11번 · 알림 방식 통일** ([불러오기 실패](admin-console-screens-2026-12-07/after-fix-1-3/160-audit-load-error-laptop.webp), [창 안 오류](admin-console-screens-2026-12-07/after-fix-1-3/161-edit-conflict-in-dialog-laptop.webp), [승인 뒤 링크](admin-console-screens-2026-12-07/after-fix-1-3/163-school-app-approved-laptop.webp), [입력칸 오류](admin-console-screens-2026-12-07/after-fix-1-3/164-game-reason-required-laptop.webp))
- 오류는 빨간 띠, 성공은 초록 띠로 통일했습니다. 띠마다 "닫기" 버튼이 있습니다.
- 띠가 나오는 자리:
  - 홈: 화면 위에 떠서 나옵니다.
  - 방 안: 종이 맨 위에 나옵니다.
  - 창이 열려 있을 때: 그 창 안 맨 위에 나옵니다.
  - 전에는 별도의 알림 창이 떴는데, 이제는 다시 로그인이 필요할 때만 뜹니다.
- 목록을 새로 못 받으면 빨간 띠에 "지금 보이는 목록은 예전 내용일 수 있습니다."와 "다시 불러오기"가 나옵니다. 보던 목록은 그대로 둡니다.
- 학교 신청을 승인하면 안내가 한 번만 나오고, 설정 링크 옆에 "링크 복사" 버튼이 있습니다. 복사가 막힌 브라우저에서는 링크 글자를 선택해 줍니다.
- 게임 거절 사유를 비우면 오류가 입력칸 바로 아래에 나옵니다.
- 창을 닫거나 취소하면 그 창의 오류도 지웁니다. 다음 창에 남지 않습니다.

**12번 나머지 · 교사 앱에 다시 반영** ([노트북](admin-console-screens-2026-12-07/after-fix-1-3/165-member-resync-failed-laptop.webp), [휴대폰](admin-console-screens-2026-12-07/after-fix-1-3/165-member-resync-failed-phone.webp))
- 반영에 실패한 교사 줄을 강조하고 "앱 반영 안 됨" 배지를 붙였습니다.
- "다시 반영" 버튼을 ⋯ 메뉴에서 꺼내 그 줄에 바로 두었습니다.
- 오류 상자에 교사 이름이 나오고, 상자 안에도 "다시 반영" 버튼이 있습니다.
- 다시 해도 실패하면 몇 번째 시도인지와 시각을 적어, 같은 문장이 반복돼 보이지 않게 했습니다.

**14번 · 필터 바로 반영**
- 상태 선택 상자를 바꾸면 바로 목록이 바뀝니다. 가입 요청, 학교 신청, 게임 검토, 감사 이력에서 "조회" 버튼은 없앴습니다.
- 학교 검색은 "검색" 버튼이나 Enter로 합니다(한글 입력 중 Enter는 무시). 상태를 바꾸면 바로 검색합니다.
- 목록이 바뀐 뒤에도 커서는 방금 쓰던 칸에 남습니다.

**16번 · 휴대폰 아래 방 줄** ([3D, 360px](admin-console-screens-2026-12-07/after-fix-1-3/166-room-strip-phone-small.webp), [2D 홈](admin-console-screens-2026-12-07/after-fix-1-3/167-room-strip-2d-phone.webp))
- 560px 이하에서는 방 줄을 4칸씩 두 줄로 놓았습니다. 7개 방이 모두 보입니다(390px, 360px에서 확인).
- 종이 높이와 2D 화면 아래 여백을 줄 높이만큼 늘려, 마지막 내용이 방 줄에 덮이지 않습니다.

**17번 · 3D 벽 위 작은 글자** ([노트북](admin-console-screens-2026-12-07/after-fix-1-3/170-home-text-laptop.webp), [휴대폰](admin-console-screens-2026-12-07/after-fix-1-3/170-home-text-phone.webp))
- 벽 부제목, 큰 판의 머리말, 작은 판의 머리말과 "목록 보기 →"를 키우고, 연한 갈색 대신 진한 글자색으로 바꿨습니다.
- 휴대폰에서는 판 자체가 작아서 작은 판 글씨는 여전히 작습니다. 휴대폰은 아래 방 줄로 이동하는 것이 주 경로입니다.

**18번 · 시간대 문구와 이름** ([어두운 화면](admin-console-screens-2026-12-07/after-fix-1-3/151-home-dark-laptop.webp))
- 어두운 화면으로 바꾸면 홈의 "한낮"이 바로 "저녁"으로 바뀝니다. 날짜도 한국 날짜입니다.
- 로그인 화면과 준비 중 문구의 이름을 "생각쑥쑥 관리실"로 맞췄습니다.

**19번 · 빈 목록 안내** ([학교 신청](admin-console-screens-2026-12-07/after-fix-1-3/172-empty-apps-laptop.webp), [초대 코드](admin-console-screens-2026-12-07/after-fix-1-3/173-empty-invites-laptop.webp), [학교 검색](admin-console-screens-2026-12-07/after-fix-1-3/174-empty-schools-search-laptop.webp))
- 빈 목록마다 이유 한 줄과 다음에 할 일 버튼을 보여 줍니다.
  - 학교 신청·게임 검토: 다른 상태를 보고 있으면 "검토 대기 보기".
  - 초대 코드: "새 초대 코드 발급"을 누르면 발급 창이 열립니다.
  - 학교·가입 요청·감사 이력·소속 교사: 검색어나 조건이 있으면 "조건 지우고 모두 보기".
- 목록을 못 불러온 경우에는 "목록을 불러오지 못했습니다."와 "다시 불러오기"가 나옵니다.

**20번 · 다듬기** ([초대 코드 상자](admin-console-screens-2026-12-07/after-fix-1-3/154-invite-code-box-laptop.webp))
- 모든 표의 "작업" 머리말을 버튼과 같은 오른쪽으로 맞췄습니다.
- 초대 코드 사용량은 "가입 완료 N명 · 진행 중 N명 · 남은 자리 N명"으로 씁니다.
- 한 번만 보이는 코드 상자는 경고색 대신 주황 테두리의 주의 상자로 바꿨습니다. 제목은 "제N세대 초대 코드를 만들었습니다"입니다.

**아직 남은 것**
- 행의 ⋯ 메뉴는 화면을 스크롤하면 닫힙니다(5장). 바꾸지 않았습니다. → 18장에서 고침
- 게임 검토 창의 승인·거절 버튼 배치는 그대로입니다. → 18장에서 고침
- 새로 추가한 외부 라이브러리는 없습니다.

**확인한 것**: 웹 단위 시험(`npm test`) 통과, 형식 검사(`tsc`) 통과, 로컬 빌드 성공(배포 안 함), 서버 시험 169개 통과·2개 건너뜀.

## 18. 남은 두 가지 고침 (2026-12-07 추가)

**1. ⋯ 메뉴가 스크롤하면 닫히던 문제** ([사진](admin-console-screens-2026-12-07/after-fix-1-3/180-menu-follows-scroll-laptop.webp))
- 전에는 종이 안이 조금만 스크롤돼도 메뉴가 닫혔습니다.
- 지금은 스크롤하는 동안 메뉴가 자기 줄의 ⋯ 버튼을 따라 움직입니다. ⋯ 버튼이 종이나 화면 밖으로 완전히 나가면 그때 닫힙니다.
- 휴대폰에서 주소창이 들어가고 나오며 화면 높이가 바뀔 때도 따라갑니다. 화면 폭이 바뀌면(가로·세로 돌리기 등) 표 배치가 달라지므로 닫습니다.
- 노트북·휴대폰에서 확인:
  - 마우스 휠과 직접 스크롤 모두 메뉴와 버튼 사이 간격이 6px로 유지됐습니다.
  - 휴대폰에서 버튼이 밖으로 나가자 메뉴가 닫혔습니다.
  - 스크롤한 뒤에도 방향키로 메뉴를 고를 수 있고, Esc를 누르면 ⋯ 버튼으로 돌아갑니다.
- 참고한 방식: 널리 쓰이는 Floating UI의 "기준 요소를 따라 다시 배치하고(autoUpdate), 기준 요소가 가려지면 숨기기(hide)" 방식입니다. 라이브러리를 들이지 않고 이 저장소의 `row-menu.ts` 안에 짧게 직접 썼습니다. 새 의존성은 없습니다.
- 아래 방 줄의 실제 위치를 재서 계산합니다. 휴대폰처럼 방 줄이 두 줄이어도, ⋯ 버튼이 방 줄 뒤로 들어가면 닫히고 메뉴가 방 줄에 가려지지 않게 위로 열립니다.

**2. 게임 검토 창의 승인·거절 버튼** ([노트북](admin-console-screens-2026-12-07/after-fix-1-3/181-game-decision-footer-laptop.webp), [휴대폰 · 사유 없이 거절](admin-console-screens-2026-12-07/after-fix-1-3/182-game-reason-required-phone.webp), [승인 확인 창](admin-console-screens-2026-12-07/after-fix-1-3/183-game-approve-confirm-laptop.webp))
- 전에는 화면 폭을 꽉 채운 초록 "승인"과 빨강 "거절"이 위아래로 붙어 있었고, 거절 버튼은 창을 내려야 보였습니다.
- 지금은 다른 창들과 같이 창 맨 아래 줄에 "닫기 · 거절 · 승인" 순서로 나란히 있습니다. 창 내용을 스크롤해도 이 줄은 항상 보입니다.
- 꽉 찬 색 버튼은 "승인" 하나뿐입니다. "거절"은 빨간 테두리 버튼입니다.
- 거절 사유 칸은 본문 맨 아래에 있고, "거절할 때만 적습니다. 교사에게 보입니다." 설명이 붙어 있습니다. 사유 없이 거절을 누르면 칸으로 이동해 바로 아래에 "사유를 입력해 주세요."가 나옵니다.
- 승인을 누르면 전처럼 확인 창이 먼저 뜹니다(이번 확인에서는 취소함).

**확인한 것**: 웹 단위 시험(메뉴가 가려졌는지 판단하는 시험 추가) 통과, 형식 검사 통과, 서버 시험 통과. 화면 확인 중 쓰기 요청은 모두 가짜 응답으로 막아 두었고, 실제로 나간 쓰기는 없었습니다.

## 19. 글꼴 적용 (2026-12-07 추가)

Google Fonts 목록에서 한글 글꼴을 골라 적용했습니다.

- **제목·방 이름·3D 벽 글씨와 큰 숫자: Hahmlet**, **본문·표·버튼: Noto Sans KR**.
- 고른 과정 ([비교 1](admin-console-screens-2026-12-07/after-fix-1-3/196-font-compare-1.webp), [비교 2](admin-console-screens-2026-12-07/after-fix-1-3/196-font-compare-2.webp)):
  - 같은 견본(벽 제목, 판, 표 한 줄, 설명 문장)을 다섯 가지 조합으로 그려 비교했습니다.
  - Gowun Batang과 Nanum Myeongjo는 굵은 글씨가 가늘어 큰 숫자와 벽 제목이 약해 보였습니다.
  - Noto Serif KR은 무난하지만 딱딱했습니다.
  - Hahmlet은 굵기를 100~900 사이에서 고를 수 있고, 굵게 써도 작은 크기에서 잘 읽혀 3D 벽 글씨에 맞았습니다.
  - 본문은 표와 숫자가 많아 가장 또렷한 Noto Sans KR로 했습니다(IBM Plex Sans KR, Gothic A1과 비교).
- **글꼴 파일은 앱과 함께 배포합니다.**
  - 디자인 문서의 "외부 글꼴·CDN을 불러오지 않는다(오프라인에서도 같은 모습)" 원칙을 지키려고, 실행 중에 Google 서버에서 받지 않게 했습니다.
  - 대신 같은 글꼴을 Fontsource 패키지(`@fontsource-variable/hahmlet` 5.3.1, `@fontsource-variable/noto-sans-kr` 5.3.2)로 넣었습니다.
  - 두 글꼴 모두 SIL Open Font License 1.1이라 함께 배포할 수 있습니다. 라이선스 전문은 `web/public/licenses/`에 넣어 사이트와 함께 나갑니다.
  - Fontsource는 Google Fonts의 같은 파일을 묶어 주는 오픈소스 프로젝트로, 꾸준히 관리되고 있습니다(확인한 날 기준 최신판이 하루 전에 나옴).
- **받는 양**: 한글은 글자 범위별로 잘게 나뉜 파일로 들어 있고(전체 214개, 5.6MB), 화면에 쓰인 글자의 파일만 받습니다.
  - 첫 접속 때 약 0.5MB(파일 18~20개)를 받고, 그다음에는 브라우저에 저장된 것을 씁니다.
  - 확인하는 동안 외부 서버로 나간 요청은 없었습니다.
- **3D 벽 글씨**: 캔버스에 그리는 글씨는 브라우저가 필요한 글꼴 조각을 스스로 받지 않습니다. 그래서 벽에 쓰는 글자를 먼저 받아 둔 뒤 한 번 더 그리게 했습니다(`scene.ts`).
  - 전에는 글꼴이 없는 컴퓨터(예: Windows)에서 바탕체·맑은 고딕으로 보였을 것입니다. 지금은 어느 컴퓨터에서나 같은 글꼴로 보입니다. ([홈](admin-console-screens-2026-12-07/after-fix-1-3/191-home-font-3d-laptop.webp), [학교](admin-console-screens-2026-12-07/after-fix-1-3/192-schools-font-3d-laptop.webp), [대화상자](admin-console-screens-2026-12-07/after-fix-1-3/193-dialog-font-laptop.webp))
- **함께 고친 것**:
  - 2D 홈의 초대 코드 판에서 긴 학교 이름이 판 밖으로 나가던 것을, 판 안에서 줄을 바꾸고 두 줄을 넘으면 "…"로 줄이게 했습니다. ([사진](admin-console-screens-2026-12-07/after-fix-1-3/195-home-2d-note-laptop.webp))
  - 처음 로딩 화면의 "관리자 시스템을 준비하는 중입니다..."를 "생각쑥쑥 관리실을 준비하는 중입니다..."로 맞췄습니다.
- **알려진 제한**:
  - 글꼴 선언이 많아 화면 스타일 파일이 30KB에서 166KB(압축 시 53KB)로 커졌습니다.
  - 첫 접속 때 글꼴이 도착하기 전 아주 잠깐 기본 글꼴로 보였다가 바뀔 수 있습니다(`font-display: swap`).
  - 제품 전체 디자인 시스템(`design-system.md`)의 `--tg-font`는 바꾸지 않았고, 관리실(`admin-room.md`, `admin-room-tokens.json`)만 바꿨습니다.

## 20. 5·6장에 남아 있던 것 고침 (2026-12-07 추가)

7장 목록에는 없었지만 5·6장에 적어 둔 문제 중 남은 것을 고쳤습니다.

**1. 목록을 내리면 찾기칸·필터와 표 머리행이 사라지던 문제 (5장 방 공통)** ([3D 노트북](admin-console-screens-2026-12-07/after-fix-1-3/200-sticky-audit-3d-laptop.webp), [2D 노트북](admin-console-screens-2026-12-07/after-fix-1-3/200-sticky-audit-2d-laptop.webp), [2D 휴대폰](admin-console-screens-2026-12-07/after-fix-1-3/200-sticky-audit-2d-phone.webp))
- 찾기·필터 줄과 표 머리행("학교명, 지역…")이 목록을 내려도 위에 남습니다.
  - 3D 관리실: 종이 맨 위에 붙습니다.
  - 2D 화면: 맨 위 머리글 바로 아래에 붙습니다.
  - 좁은 종이(태블릿·휴대폰)에서는 표가 카드로 바뀌어 머리행이 없으므로 찾기·필터 줄만 남습니다.
- 표 머리행이 붙어 있으려면 표 둘레의 가로 스크롤 상자를 풀어야 해서, 표가 표 모양으로 보이는 넓은 종이(761px 이상)에서만 풀었습니다. 모든 방·크기에서 표가 종이 밖으로 넘치지 않음을 확인했습니다.
- 줄이 머리행 뒤로 들어가면 그 줄의 ⋯ 메뉴도 닫힙니다(18장의 메뉴 따라가기와 같은 규칙).
- 함께 고친 것: 2D 화면에서 방을 옮겨도 앞 방에서 내린 위치가 그대로 남던 것을, 새 방은 맨 위부터 보이게 했습니다.

**2. 게임 검토 창의 작은 글자 (5장 게임 검토, 6장 글자 크기)** ([사진](admin-console-screens-2026-12-07/after-fix-1-3/201-game-dialog-small-text-laptop.webp))
- 파일 크기 "(2KB)"를 10.7px에서 12px로 키웠습니다. 이제 화면의 HTML 글자 중 12px보다 작은 것은 없습니다.
- 패키지 지문(SHA-256)은 이름표 다음 줄에 한 덩어리로 둡니다. 칸이 좁을 때만 줄을 바꿉니다.

**3. 입력칸 테두리 대비 (6장 색 대비)** ([사진](admin-console-screens-2026-12-07/after-fix-1-3/202-field-border-laptop.webp))
- 입력칸·선택 상자 테두리는 바탕색에 따라 2.6~3.0:1이었습니다. 글자가 아닌 경계선의 기준은 3:1입니다.
- 입력칸 전용 테두리 색 `--adm-field-border`를 새로 두었습니다.
  - 밝은 화면 `#857660`: 3.6~4.2:1.
  - 어두운 화면 `#918470`: 3.7~4.8:1.
- 표 머리선·종이 가장자리 같은 장식 선은 그대로 두어, 화면 전체가 무거워지지 않게 했습니다. 관리실 디자인 문서와 토큰 파일에도 적었습니다.

**남겨 둔 것** → 세 가지 모두 21장에서 고침
- 3D 관리실의 좌우 화살표와 아래 방 줄이 같은 일을 하는 두 가지 길이라는 지적(5장 홈).
- 학교 줄의 "정보 수정·소속 교사·학교 관리자"가 ⋯ 메뉴 안에 있어 찾기 어렵다는 지적(5장 학교).
- 노트북에서 목록 맨 아래 줄이 종이 가장자리에 반쯤 걸려 보이는 것(5장 방 공통).

## 21. 남겨 두었던 세 가지 고침 (2026-12-07 추가)

**1. 3D 좌우 화살표** ([홈](admin-console-screens-2026-12-07/after-fix-1-3/210-home-arrows-laptop.webp))
- 방 안(종이가 걸린 벽)에서는 화살표를 숨겼습니다. 방을 옮기는 길은 아래 방 줄 하나뿐이라, 표 옆에 뜬 화살표가 표의 버튼처럼 보이던 문제가 없어졌습니다.
- 표가 없는 홈 벽에서만 보이고, 돌아갈 벽 이름이 함께 적힙니다("‹ 감사 이력", "가입 요청 ›"). 화면 읽기 프로그램에는 "오른쪽 가입 요청 벽으로"처럼 읽힙니다.
  - 홈에서 오른쪽 화살표를 누르면 가입 요청 벽으로 돌고, 그 방에서는 화살표가 사라집니다.
  - 휴대폰(700px 이하)에서는 전처럼 보이지 않습니다.
- 키보드 ←/→로 벽을 돌리는 기능은 그대로입니다.

**2. 학교 줄의 숨은 메뉴** ([사진](admin-console-screens-2026-12-07/after-fix-1-3/211-school-manage-menu-laptop.webp))
- 아이콘뿐이던 "⋯" 버튼을 글자가 있는 "관리 ▾" 버튼으로 바꿨습니다. 누르면 "정보 수정 · 소속 교사 · 학교 관리자"가 나옵니다.
- 버튼 수를 늘리지 않았으므로 "한 화면 기본 버튼 하나"(초록은 "새 학교 등록"뿐) 원칙은 그대로입니다.
- 화면 읽기 프로그램에는 "○○학교 관리"로 읽혀, 보이는 글자와 같습니다.
- 다른 방의 ⋯ 메뉴(초대 코드 회전·폐기, 학교 신청 반려)는 덜 자주 쓰는 일이라 그대로 두었습니다.

**3. 종이 끝에 반쯤 걸린 마지막 줄** ([노트북](admin-console-screens-2026-12-07/after-fix-1-3/212-more-below-laptop.webp), [휴대폰](admin-console-screens-2026-12-07/after-fix-1-3/212-more-below-phone.webp), [목록 끝](admin-console-screens-2026-12-07/after-fix-1-3/213-list-end-laptop.webp))
- 3D 종이 아래에 더 볼 내용이 있으면, 종이 아래 가장자리가 부드럽게 흐려지고 "아래로 더 보기 ↓"가 적힙니다. 잘린 줄이 "깨진 화면"이 아니라 "아래에 더 있음"으로 읽힙니다.
- 끝까지 내리면 흐림과 글자가 사라져 마지막 줄이 온전히 보입니다. 목록이 짧아 다 보이면 처음부터 나오지 않습니다.
- 흐린 부분 아래의 버튼도 그대로 누를 수 있습니다.
- 2D 화면은 페이지 전체가 스크롤되는 보통 웹 화면이라 넣지 않았습니다.

**확인한 것**: 웹 단위 시험("관리" 메뉴 단추 시험 추가) 통과, 형식 검사 통과, 로컬 빌드 성공(배포 안 함), 서버 시험 통과. 노트북·휴대폰에서 확인했습니다.

## 22. 고친 뒤 전체 화면 다시 점검 (2026-12-07 추가)

17~21장에서 고친 것이 다른 화면을 망가뜨리지 않았는지, 모든 방을 처음부터 다시 둘러봤습니다.
- 범위: 휴대폰·태블릿·노트북·큰 화면 네 가지 크기 × 모든 방·대화상자·확인 창, 밝은·어두운 화면, 2D 화면, 보기 전용 계정. 사진 152장.
- 지키는 것: 합성 데이터와 로컬 에뮬레이터만 썼습니다. 관리 작업(저장·배정·보관 등)은 모두 시험용으로 막아, 실제로 나간 쓰기 요청은 0건입니다.

**문제없던 것**
- 가로 스크롤, 화면 밖으로 나간 글자, 낮은 글자 대비, 너무 작은 누름 영역은 하나도 없었습니다.
- 3D에서 방 제목(h2)이 "잘림"으로 잡혔지만, 벽에 이미 그려진 제목과 겹치지 않게 일부러 화면에서만 숨긴 것입니다(화면 읽기 프로그램은 읽음).
- 콘솔 오류는 일부러 틀린 비밀번호를 넣은 시험과 로그인 전 401뿐이었습니다.

**새로 찾아 고친 것 세 가지**

**1. 휴대폰에서 찾기 줄이 종이 절반을 가림** ([학교, 고친 뒤](admin-console-screens-2026-12-07/after-fix-1-3/220-schools-scrolled-phone.webp), [감사 이력](admin-console-screens-2026-12-07/after-fix-1-3/221-audit-scrolled-phone.webp))
- 19장에서 찾기·거르기 줄을 종이 위쪽에 붙여 두었는데, 휴대폰의 학교 방에서는 이 줄이 찾기칸·선택 상자·검색 버튼 세 줄(약 150px)로 쌓입니다. 목록을 내려도 이 세 줄이 남아 종이 절반을 가렸습니다.
- 이제 찾기 줄이 한 줄일 때만 위쪽에 붙습니다. 여러 줄로 쌓이면 목록과 함께 올라갑니다.
  - 휴대폰 학교 방: 함께 올라감. 감사 이력처럼 선택 상자 하나뿐인 방은 휴대폰에서도 붙어 있습니다.
  - 노트북·큰 화면: 모든 방에서 전처럼 붙어 있고, 표 머리줄도 그 바로 아래에 붙습니다.

**2. 휴대폰 아래 방 줄의 숫자 배지가 11px** ([사진](admin-console-screens-2026-12-07/after-fix-1-3/222-room-strip-badge-phone.webp))
- 16장에서 휴대폰 방 줄을 두 줄로 바꿀 때 배지 숫자를 11px로 줄였는데, 18장의 "12px 미만 글자 없음" 기준에 어긋났습니다.
- 12px로 키우고 배지 크기도 18px에서 20px로 맞췄습니다. 방 줄은 여전히 두 줄에 들어갑니다.

**3. 소속 교사 창의 명부가 너무 짧음** ([고치기 전](admin-console-screens-2026-12-07/after-fix-1-3/223-before-members-laptop.webp), [노트북](admin-console-screens-2026-12-07/after-fix-1-3/223-members-laptop.webp), [큰 화면](admin-console-screens-2026-12-07/after-fix-1-3/224-members-desktop.webp))
- 명부 칸 높이가 220px로 고정되어, 창 아래에 빈 자리가 있어도 교사가 세 명 남짓만 보였습니다.
- 화면 높이에 맞춰 220~420px 사이로 늘어나게 했습니다. 노트북은 약 5명, 큰 화면은 약 6명이 한 번에 보입니다.
- 휴대폰은 전처럼 칸 안 스크롤 없이 창 전체가 내려갑니다.

**확인한 것**: 웹 단위 시험 통과, 형식 검사 통과, 로컬 빌드 성공(배포 안 함), 서버 시험 169개 통과(2개 건너뜀). 휴대폰·노트북·큰 화면에서 사진으로 확인했습니다. 새로 넣은 외부 패키지는 없습니다.
