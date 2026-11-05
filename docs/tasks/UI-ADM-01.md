# UI-ADM-01 운영자 관리 콘솔 디자인 통일

## 목표
운영자 관리 콘솔(`web/`)을 공통 디자인 시스템(`docs/design/design-system.md`, `docs/design/tokens.json`)에 맞추고 밝게·어둡게 전환을 넣는다. 동작은 바꾸지 않는다. design-system.md를 먼저 끝까지 읽는다.

## 현재 상태
- Vite 5 + TypeScript, 프레임워크 없음. 화면 전부가 `web/src/main.ts`(약 1800행)의 문자열 템플릿 + `innerHTML`. 스타일은 `web/src/style.css`(576행) 하나, 토큰은 1~16행 `:root`(`--primary #2563eb` 파랑 계열).
- 화면: 로그인 `renderLogin`(285행), 대시보드 `renderDashboard`(361행, 제목 "생각쑥쑥 관리자 콘솔" 385행, 탭 버튼 `data-tab` 401~413행), 탭 내용 `renderTabContent`(430행: home 447, schools 493, invites 556, join_requests 638, audit 710), 모달 `renderModalContent`(763행~: school_admins, create_school, edit_school, issue_invite, rotate_invite, review_request, school_members).
- `aria-` 사용이 2곳뿐이다.

## 구현 결정
1. `web/src/style.css` 맨 위를 design-system.md 2절 형식의 토큰(전부)으로 바꾼다. 기존 변수(`--primary`, `--primary-hover`, `--bg-main`, `--bg-card`, `--text-main`, `--text-muted`, `--border`, `--danger*`, `--success*`, `--warning*`, `--radius`)는 남기고 새 토큰을 가리키게 한다. 예: `--primary: var(--tg-accent);`. 단 `--primary`를 글자색으로 쓰는 곳은 `--tg-accent-text`로 바꾼다(초록 위 흰 글자 금지, 기본 버튼 글자는 `--tg-on-accent`).
2. 나머지 규칙의 색·모서리·간격을 토큰으로 바꾼다. 버튼·입력칸·카드·표·모달·탭은 design-system.md 4절.
3. 탭(`.tab-btn`)은 밑줄형: 비활성 `--tg-text-muted`, 활성 `--tg-text` + 아래 2px `--tg-accent`. 탭 묶음에 `role="tablist"`, 각 탭에 `role="tab"`과 `aria-selected`. 탭 내용 영역에 `role="tabpanel"`.
4. 모달: `role="dialog"`, `aria-modal="true"`, 제목 요소에 id를 주고 `aria-labelledby`로 연결. `Esc`로 닫기가 없으면 추가(기존 닫기 함수 호출). 열릴 때 첫 입력칸에 초점.
5. 밝게·어둡게: 
   - `web/index.html` `<head>`의 스타일 앞에 인라인 스크립트로 `localStorage["thinkgrow-theme"]`가 `"dark"`면 `<html data-theme="dark">`, 아니면 `"light"`(try/catch).
   - 새 `web/src/theme.ts`: `getTheme()`, `setTheme(t)`, `themeToggleHtml()`(`<button id="theme-toggle" class="theme-toggle" type="button" aria-pressed="…">어두운 화면|밝은 화면</button>`), `bindThemeToggle(root)`.
   - `renderLogin`과 `renderDashboard`의 머리글 오른쪽에 `themeToggleHtml()`을 넣고, 각 화면의 이벤트 연결 함수에서 `bindThemeToggle`을 부른다(`render()`가 `innerHTML`을 다시 쓰므로 매번 연결).
6. 대시보드 머리: 제목 "생각쑥쑥 관리자 콘솔"과 로고 표시는 그대로, 오른쪽에 테마 버튼·로그아웃. 본문 최대 폭 1200px.

## 건드리지 말 것
- 시험이 찾는 문구·id: 제목 "생각쑥쑥 관리자 콘솔", 버튼 "학교 관리", "학교 관리자", "관리자 지정", "권한 해제", "초대 코드 관리", "가입 요청함", 문구 "지정된 관리자가 없습니다.", "승인됨", "이메일 주소와 일치하지 않습니다", 입력칸 `#email`, `#password`, `#submit-btn`. 버튼 이름은 정확히 같아야 한다(Playwright `exact: true`).
- `escapeHtml` 사용 방식(모든 사용자 값은 계속 이스케이프), `web/src/api.ts`, `web/src/auth.ts`, `web/src/types.ts`, `api/` 백엔드.
- `main.ts`의 상태(`state`), 이벤트 동작, API 호출. 바꾸는 것은 템플릿의 class·속성·감싸는 요소, 그리고 구현 결정 4·5의 추가뿐.
- 커밋 안 된 파일 `docs/admin-signup-verified-2026-10-22.png`, `docs/notice-ui-release-2026-10-24.json`(개인 정보 포함, 절대 커밋·수정 금지).
- 외부 글꼴·CDN 추가, 배포·푸시.

## 테스트
- 새 `tests/test_design_tokens.py`: `docs/design/tokens.json`의 값이 `web/src/style.css`의 `:root`(fixed + light)와 `:root[data-theme="dark"]`(dark)에 같은 값으로 있다.
- 실행(작업 폴더에서, 원래 저장소 가상환경 사용):
  - `D:\ThinkGrow-Work\thinkgrow-admin\.venv\Scripts\python.exe -m pytest`
  - `cd web; npm ci; npm test; npm run build`
  - `node tests/test_school_admin_ui.js`, `node tests/run_stage05_browser.js` (Chrome·서버 준비가 안 되면 고치지 말고 보고. `run_stage05_browser.js`는 다른 저장소의 교사 화면도 여니, 그 부분 실패는 원인만 보고)
- 화면 사진: 새 `tests/capture_admin_screens.js`(Playwright, `tests/test_school_admin_ui.js`처럼 `web/dist`를 띄우고 응답은 합성 데이터로 가로챔). 화면: `login`, `home`, `schools`, `invites`, `join-requests`, `audit`, `modal-school-admins`. 결과 `docs/ui-screens/UI-ADM-01/<화면>-<light|dark>-<1280|390>.png`.

## 완료 확인
- [ ] pytest, npm test, npm run build 통과, Playwright 시험 결과 보고
- [ ] `docs/ui-screens/UI-ADM-01/`에 28장
- [ ] 초록 배경 위 흰 글자 없음, 어두운 화면에서 안 읽히는 글자 없음
- [ ] 커밋 1개
