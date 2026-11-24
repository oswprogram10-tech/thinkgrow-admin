# ADM-ROOM-01 관리실 바탕: 색·머리글·아래 방 띠·홈 정리 (2D)

## 목표
관리자 콘솔을 시안의 '햇살 드는 관리실' 색과 글씨로 바꾼다. 이 카드는 3D 없이 2D로만 만든다.
- 탭은 화면 아래에 뜬 '방 띠'로 옮긴다.
- 홈은 운영자가 처리할 일을 바로 보여 주는 화면으로 바꾼다.
- 각 탭 내용은 '벽에 걸린 종이' 한 장 틀에 담는다.

먼저 읽을 것:
- `docs/tasks/ADM-ROOM-plan.md`
- 시안 `docs/design/drafts/admin-room-2026-11-24.html`의 CSS와 HTML. 3D 스크립트는 이 카드 범위가 아니다.
- 시안 사진 `docs/ui-screens/ADM-ROOM-draft/`

## 현재 상태 (main 4aa35a0)
- `web/src/main.ts`(2136행)
  - 화면 전체를 `innerHTML`로 다시 그린다. `render()`는 332행이다.
  - 대시보드 `renderDashboard`(473행)
    - 머리: 제목 "생각쑥쑥 관리자 콘솔", 개발용 배지 "2단계 완성 (학교·초대코드·가입심사)", 이메일과 UID
    - 탭 7개: `.tab-nav`, `.tab-btn[data-tab]`, `role="tab"`. 학교 신청과 게임 검토는 권한이 있을 때만 보인다.
  - 홈 `renderHomeTab`(571행): 관리자 계정 상태(UID, 권한 문자열), 가입 심사 현황, 등록된 학교, '2단계 구현 상태 요약'(AT03 같은 개발 메모)
  - 각 탭 `render*Tab`(617~1095행)은 `.action-bar` + `.table-container` + `.data-table` 구조다.
  - 로그인 `renderLogin`(389행)
- `web/src/style.css`(872행)
  - 공통 토큰 `--tg-*`를 쓴다. 토큰 값은 `tests/test_design_tokens.py`가 검사한다.
  - 옛 변수 `--primary` 등은 `--tg-*`를 가리킨다.
- `refreshData()`(216행)는 학교와 가입 요청을 늘 불러온다. 학교 신청·게임 검토 목록은 그 탭을 열 때만 불러온다.

## 구현 결정
1. **관리실 토큰**
   - 새 `docs/design/admin-room-tokens.json`을 만든다. 형식은 `tokens.json`과 같게, `themed.light`/`themed.dark`와 `fixed`로 나눈다.
   - 값은 시안 `:root`·`:root[data-theme="dark"]`의 `--a-*`를 이름만 `--adm-*`로 바꿔 그대로 옮긴다.
     - 색 토큰: bg, surface, surface-2, glass, text, muted, line, line-strong, accent, on-accent, accent-text, accent-soft, clay, clay-text, clay-soft, olive, danger, danger-soft, focus, shadow
     - 글꼴: serif, sans
     - 모서리: radius-sm
   - `web/src/style.css`에서 공통 `:root`(`--tg-*`) 블록과 `:root[data-theme="dark"]` 블록은 그대로 둔다. 그 바로 뒤에 `:root{--adm-*…}`와 `:root[data-theme="dark"]{--adm-*…}` 블록을 하나씩 추가한다.
     - 주의: `test_design_tokens.py`의 `block()`은 첫 번째 `:root{`만 읽는다. 그래서 공통 블록이 파일 맨 위에 남아 있어야 한다.
   - 옛 변수(`--primary`, `--bg-main` 등)는 공통 블록에 그대로 둔다. `test_legacy_variables_point_at_new_tokens`가 첫 `:root` 블록에서 `var(--tg-` 연결을 요구하기 때문이다. 시험을 느슨하게 바꾸지 않는다.
   - 대신 `style.css`의 화면 규칙은 전부 `--adm-*`만 쓰게 바꾼다. 옛 변수나 `--tg-*`를 직접 쓰는 규칙이 남으면 안 된다. 확인 방법: 토큰 블록 밖에서 `var(--primary`, `var(--tg-` 등을 grep해 0건.
   - `main.ts` 템플릿의 인라인 `style="…var(--tg-…)…"`도 `--adm-*`로 바꾼다. 가능하면 클래스로 옮긴다.
   - 새 `tests/test_admin_room_tokens.py`: `admin-room-tokens.json`의 값이 `style.css`의 관리자 블록 두 곳에 같은 값으로 있는지 확인한다.
   - 새 `docs/design/admin-room.md`(짧게)에 적을 것:
     - 관리자 콘솔만 이 토큰을 쓰는 이유
     - 색의 역할: 테라코타는 '처리할 일', 짙은 새싹 초록은 '기본 버튼', 빨강은 '되돌릴 수 없음'
     - 글꼴 순서
     - 3D 관리실 구조 요약(03에서 채울 자리)
2. **바탕과 글씨**
   - `body`: 배경 `--adm-bg`, 글자 `--adm-text`, `--adm-sans`, `word-break: keep-all`
   - 화면 제목·방 이름·홈 헤드라인은 `--adm-serif`
   - 버튼(`.btn`, `.btn-primary`, `.btn-secondary`, `.btn-danger`, `.btn-sm`), 입력칸, 칩(`.badge-*`), 표는 시안의 `.btn*`, `.field`, `.chip`, `table/th/td` 규칙을 따른다. 클래스 이름은 지금 것을 그대로 쓴다.
     - `.btn-secondary`는 시안의 기본 `.btn`(테두리만)이다.
     - `.badge-active`는 `.chip.ok`, `.badge-closed`는 `.chip.pause`, `.badge-archived`는 `.chip.off` 모양으로 만든다.
3. **머리글**(`renderDashboard`의 `<header class="navbar">`)
   - 왼쪽: 새싹 아이콘 SVG(시안 `.brand svg` 그대로) + 제목 `<h1 class="brand-title">생각쑥쑥 관리실</h1>`
   - 지우는 것: 개발용 배지 "2단계 완성…", UID 줄
   - 오른쪽 순서:
     - 환경 배지. 지금 `envBadge`가 production이 아닐 때만 보이는 방식을 유지한다. 글은 "시험 서버" 또는 "로컬"이고 `.env` 모양이다.
     - 이메일 알약 `.user-email`(`title`에 전체 주소)
     - 테마 버튼(`themeToggleHtml()`, 해 아이콘 + 글)
     - 로그아웃(아이콘 + 글)
   - 폭 700px 이하: 이메일, 환경 배지, 버튼 글을 숨기고 아이콘만 남긴다. 아이콘 버튼에는 `aria-label`을 단다.
   - 머리글은 `position: fixed` 투명 바탕에 버튼만 유리(`--adm-glass` + blur)다. 3D 카드(03)를 위한 준비다. 3D가 없는 지금은 `body:not(.room-3d) .navbar`에 `--adm-bg` 바탕과 아래 줄을 준다.
4. **아래 방 띠**
   - 지금 `.tab-nav`를 화면 아래 가운데에 뜬 알약 띠로 바꾼다(시안 `.rooms`/`.room`).
   - `role="tablist"`, `.tab-btn`, `data-tab`, `role="tab"`, `aria-selected`는 그대로 둔다.
   - 활성 탭은 진한 알약(바탕 `--adm-text`, 글 `--adm-bg`)이다.
   - 탭 글과 순서: 홈 · 가입 요청 · 학교 신청 · 게임 검토 · 학교 · 초대 코드 · 감사 이력
     - 학교 신청과 게임 검토는 지금처럼 권한이 있을 때만 보인다.
     - 이 순서가 03의 벽 순서가 된다.
   - 대기 건수 배지 `.count`(테라코타, 0이면 숨김): 가입 요청 = `pendingRequestsCount`, 학교 신청 = 대기 신청 수, 게임 검토 = 검토 대기 수
   - 띠가 내용을 가리지 않도록 본문 아래 여백을 110px 이상 둔다. 좁은 화면에서는 띠가 가로로 스크롤되고, 활성 탭이 보이도록 `scrollIntoView({inline:'center'})`한다.
   - 키보드: 띠 안에서 ←/→로 탭 사이 초점을 옮긴다(roving tabindex). Enter/Space로 연다.
5. **홈에 필요한 건수**
   - `state`에 `pendingSchoolApplicationsCount`와 `pendingGameReviewsCount`(숫자, 기본 0)를 추가한다.
   - `refreshData()`의 `Promise.all`에 두 요청을 더한다. 둘 다 권한이 있고 `state.activeTab === 'home'`일 때만 보낸다.
     - `canReadSchools()`면 `fetchSchoolApplications('pending')`
     - `canReviewGames()`면 `fetchGameReviews('pending_review')`
   - 받은 목록 길이로 건수를 채운다.
   - 학교 신청·게임 검토 탭이 상태 'pending'/'pending_review'로 목록을 불러올 때도 같은 건수를 갱신한다.
   - 실패하면 건수만 그대로 둔다(오류 줄을 띄우지 않는다).
6. **홈**(`renderHomeTab`)
   - 지우는 것: 관리자 계정 상태 카드(UID, 권한 문자열), '2단계 구현 상태 요약' 카드
   - 맨 위: 작은 머리말 `.eyebrow`(오늘 날짜 `Intl.DateTimeFormat('ko-KR',{month:'long',day:'numeric',weekday:'long'})` + " · 한낮" 또는 " · 저녁"(테마에 따라)), 세리프 헤드라인 "처리할 일 N건". N은 보이는 대기 건수의 합이다.
   - `.card-grid`(클래스 유지, 시험이 찾는다) 안의 '판' 카드:
     - 가입 요청, 학교 신청(권한 있을 때), 게임 검토(권한 있을 때): 작은 설명, 세리프 방 이름, 큰 테라코타 숫자, "건 대기"(0이면 회색 숫자와 "처리할 일 없음"), 아래 "열어 보기 →"
     - 등록 학교 수 판 → 학교 탭
     - 쓰는 초대 코드 판 → 초대 코드 탭. 선택된 학교의 사용 중 코드 수다. 학교를 고르지 않았으면 이 판은 빼도 된다.
     - 판 전체가 `<button type="button" data-go-tab="…">` 하나다.
   - 기존 `#btn-go-requests`, `#btn-go-schools` id는 각각 가입 요청 판과 등록 학교 판 버튼에 그대로 붙인다.
   - 모양: 종이 카드(바탕 `--adm-surface`, 그림자 `--adm-shadow`). 시안 3D 판의 글 배치를 2D로 옮긴다.
7. **탭 내용을 종이 틀로**
   - `#tab-content`에 `class="wall-panel"`을 주고 종이 모양으로 만든다: 바탕 `--adm-surface`, 모서리 3px, 위아래에 나무 막대 느낌의 4px `--adm-line-strong`(밝음) 테두리(시안 사진의 막대를 2D로 단순화), 그림자. 최대 폭 1200px.
   - 각 탭 맨 위에 방 이름 `<h2 class="room-title">`(세리프 32px)과 한 줄 설명 `<p class="room-desc">`을 둔다. 설명 글은 시안 `.panel-head p`를 쓴다.
     - 학교 탭의 설명은 실제 수로 만든다: "등록된 학교 N곳 · 가입 일시 중단 M곳"
     - 홈에는 방 이름 대신 6의 헤드라인을 둔다.
   - `.action-bar`는 시안 `.panel-head` + `.toolbar` 배치로 바꾼다. 기본 버튼은 오른쪽 위에 하나만 둔다.
     - 버튼 글 앞의 "+ "는 뗀다: "새 학교 등록", "새 초대 코드 발급"
   - 표: 줄무늬 없음, 머리행 아래 `--adm-line-strong` 줄, 행 사이 `--adm-line`. 폭 700px 이하에서는 시안처럼 행을 카드로 바꾼다(`td[data-label]` 추가).
     - 학교 표에는 '버전'(rev) 열이 있다. 이 열은 보이지 않게만 숨긴다(`.col-revision{display:none}`). 정보는 남긴다.
8. **로그인 화면**: 같은 토큰으로 색과 글씨만 바꾼다(가운데 종이 카드, 세리프 제목 "생각쑥쑥 관리실"). 배치와 동작은 그대로 둔다.
9. **문서 제목**: `web/index.html`의 `<title>`을 "생각쑥쑥 관리실"로 바꾼다.

## 바뀌는 이름과 고칠 시험
| 전 | 후 | 고칠 곳 |
|---|---|---|
| 제목 heading "생각쑥쑥 관리자 콘솔" | "생각쑥쑥 관리실" | `tests/run_stage05_browser.js:69` |
| 탭 "학교 관리" | "학교" | `run_stage05_browser.js:72` (`exact:true` 그대로) |
| 탭 "초대 코드 관리" | "초대 코드" | `run_stage05_browser.js:87` |
| 탭 "가입 요청함" | "가입 요청"(+ 배지 숫자) | `getByRole('tab', { name })`가 배지 숫자까지 읽는지 확인. 배지에 `aria-hidden="true"`를 달고 탭 `aria-label`에 "가입 요청, 3건 대기"처럼 넣는다. 시험은 이름 앞부분 정규식이나 `data-tab`으로 찾게 고친다 |
| 탭 "관리 홈" | "홈" | 찾는 시험 없음 |

`run_stage05_browser.js`는 실제 에뮬레이터와 다른 저장소의 교사 화면까지 쓴다.
- 이번 카드에서 고칠 곳은 위 행들뿐이다.
- 끝까지 돌릴 수 없으면 바꾼 줄만 보고한다.

## 건드리지 말 것
- 시험이 찾는 id·클래스
  - `.tab-nav`, `.tab-btn`, `[data-tab]`, `.card-grid`, `.modal-dialog`
  - `#school-search-input`, `#btn-open-create-school`, `#invite-school-select`, `#btn-open-issue-invite`, `#req-status-select`, `#audit-action-select`
  - 학교 행의 `td small`(학교 id), 버튼 글 "학교 관리자"
  - 입력칸 `#email`, `#password`, `#submit-btn`
- `escapeHtml` 쓰는 방식, `api.ts`(새 함수 없이 기존 `fetchSchoolApplications`·`fetchGameReviews`를 씀), `auth.ts`, `session-activity.ts`, `api/` 백엔드
- 모달의 구조와 동작. 색만 토큰으로 따라온다.
- 커밋 안 된 두 파일(`docs/admin-signup-verified-2026-10-22.png`, `docs/notice-ui-release-2026-10-24.json`)
- 외부 글꼴·CDN, 배포·푸시

## 테스트
- `D:\ThinkGrow-Work\thinkgrow-admin\.venv\Scripts\python.exe -m pytest`(새 `test_admin_room_tokens.py` 포함)
- `cd web; npm ci; npm test; npm run build`
- `node tests/test_school_admin_ui.js`
- `node tests/run_stage05_browser.js`: 준비가 안 되면 원인만 보고
- 화면 사진: `tests/capture_admin_screens.js`
  - 결과 폴더를 `docs/ui-screens/ADM-ROOM-01/`로 바꾼다.
  - 합성 응답에 학교 신청 1건과 게임 검토 2건 대기를 넣는다. 권한도 `games.review`를 포함하게 한다.
  - 화면: login, home, schools, invites, join-requests, school-applications, game-reviews, audit, modal-school-admins
  - 각각 밝게·어둡게 × 1280·390

## 완료 확인
- [ ] pytest, npm test, npm run build 통과, 브라우저 시험 결과 보고
- [ ] `docs/ui-screens/ADM-ROOM-01/` 36장. 홈에 개발 메모·UID·권한 문자열이 없다. 대기 건수가 띠와 홈 판에 같게 나온다.
- [ ] 390px에서 가로 스크롤 없음. 띠가 표 마지막 줄을 가리지 않는다(맨 아래까지 내렸을 때).
- [ ] 어두운 화면에서 안 읽히는 글자 없음
- [ ] 커밋 1개
