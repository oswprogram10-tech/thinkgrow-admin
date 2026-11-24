# ADM-ROOM 계획: 햇살 드는 관리실 (2026-11-24)

운영자 관리 콘솔(`web/`)의 겉모습과 이동 방식을 시안대로 바꾼다.
- 시안: `docs/design/drafts/admin-room-2026-11-24.html`(원본 `D:\ThinkGrow-Work\design-drafts\admin-solano\src.html`)
  - three.js는 시안 파일에 들어 있지 않다. 열어 보려면 `D:\ThinkGrow-Work\design-drafts\admin-solano-2026-11-24.html`을 연다.
- 시안 사진: `docs/ui-screens/ADM-ROOM-draft/`
- 참고 사이트: Scrolltide의 'Solano' 템플릿(유료). **분위기와 '벽을 돌아보는' 이동 방식만** 참고한다. 그 사이트의 코드, 로고, 장면 구성, 글은 가져오지 않는다.

## 사용자가 정한 것
1. 고칠 곳은 홈, 머리글·탭, 목록·표, 확인창 네 가지다.
2. 분위기는 크림색 회벽에 해질녘 햇살, 세리프 제목, 아래에 뜬 '방 고르기 띠'다.
3. 3D는 관리실 하나로 만든다. 방 가운데에서 몸을 돌려 벽을 본다.
   - 정면 벽은 홈이다. 처리할 일 판이 봉에 걸려 있다.
   - 나머지 방은 각각 벽 하나다. 방 이름과 큰 종이가 걸려 있고, 그 종이 위에 표가 뜬다.
4. 위 방식으로 카드를 만든다(2026-11-24 "이대로 카드 만들기").

## 카드와 순서
| 순서 | 카드 | 내용 | 의존 |
|---|---|---|---|
| 1 | ADM-ROOM-01 | 관리실 색·글씨 토큰, 머리글, 아래 방 띠, 홈 할 일 정리, 탭 내용을 '종이' 틀로(2D) | 없음 |
| 2 | ADM-ROOM-02 | 화면 안 확인창(`confirm`/`alert` 없애기), 표 줄마다 버튼 하나 + 더보기 메뉴 | 01(같은 파일, 이어서) |
| 3 | ADM-ROOM-03 | 3D 관리실(three.js): 일곱 벽, 홈 판, 벽으로 몸 돌리기, 종이 위 HTML 자리 맞추기 | 01, 02 |

세 카드 모두 `web/src/main.ts`와 `web/src/style.css`를 고친다. 그래서 순서대로 진행한다. 각 카드는 앞 카드가 로컬 `main`에 합쳐진 뒤 시작한다.

## 모든 카드 공통 결정
- **동작:** 동작·API·데이터 흐름은 바꾸지 않는다. 다음 두 가지만 예외다.
  - 홈에서 대기 건수를 보여 주려고 학교 신청·게임 검토 대기 목록을 미리 불러온다(01).
  - 확인창을 화면 안 창으로 바꾼다(02).
- **가입 요청:** 줄마다 승인·반려 버튼을 바로 두지 않는다. 지금처럼 '심사' 창에서 처리한다. 시안의 승인·반려 버튼은 보기용이었다. 좌석 예약과 사유 입력이 심사 창에 있기 때문이다.
- **색 토큰:** 공통 토큰(`--tg-*`, `docs/design/tokens.json`)은 세 저장소가 함께 쓴다. 그래서 그대로 두고, 관리자 콘솔 전용 토큰 `--adm-*`을 새로 둔다.
  - 정본은 `docs/design/admin-room-tokens.json`, 설명은 `docs/design/admin-room.md`다.
  - `tests/test_design_tokens.py`의 `--tg-*` 검사는 계속 통과해야 한다.
- **글꼴:** 외부 글꼴과 CDN은 쓰지 않는다. 세리프 제목은 운영체제 글꼴 순서로 쓴다: `"Noto Serif KR", "Batang", "바탕", "AppleMyungjo", serif`. Windows에는 바탕체가 늘 있다.
- **시험이 찾는 이름:** 시험이 찾는 이름을 바꾸면 같은 카드에서 시험도 고친다. 바뀌는 이름은 각 카드에 적어 두었다.
  - 대상 시험: `tests/run_stage05_browser.js`, `tests/test_school_admin_ui.js`, `tests/capture_admin_screens.js`
- **3D가 안 될 때:** 시험 브라우저는 `--disable-gpu`로 돌아서 WebGL이 없을 수 있다. 3D가 안 되면 01·02의 2D 화면이 그대로 나와야 한다. 기존 시험은 2D 경로에서 통과해야 한다.
- **푸시·배포:** 하지 않는다. 검수가 끝나면 로컬 `main`에만 합친다.
- **커밋 작성자:** `252700324+oswprogram10-tech@users.noreply.github.com`
- **손대지 말 파일:** 커밋 안 된 `docs/admin-signup-verified-2026-10-22.png`, `docs/notice-ui-release-2026-10-24.json`은 절대 커밋하거나 수정하지 않는다.
