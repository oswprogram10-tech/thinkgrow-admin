# 관리실 디자인 (2026-11-24)

운영자 관리 콘솔(`web/`)의 겉모습 기준이다. 시안은 `drafts/admin-room-2026-11-24.html`, 계획은 `docs/tasks/ADM-ROOM-plan.md`.

## 1. 왜 관리자 콘솔만 따로 쓰나
- 공통 토큰(`--tg-*`, `tokens.json`)은 교사·학생 앱, 공개 페이지, 오프라인 앱과 함께 쓰는 값이라 이 저장소에서 마음대로 바꿀 수 없다.
- 관리자 콘솔은 운영자만 쓰는 화면이라 '햇살 드는 관리실'(크림색 회벽, 세리프 제목, 아래에 뜬 방 띠)로 따로 간다.
- 그래서 `--adm-*` 토큰을 새로 둔다. 정본은 `admin-room-tokens.json`이고, `web/src/style.css`의 관리자 블록 두 곳(밝게·어둡게)과 `tests/test_admin_room_tokens.py`가 같은 값인지 검사한다.
- `style.css` 맨 위의 공통 `:root`(`--tg-*`와 옛 변수)와 그 어두운 블록은 그대로 둔다(`tests/test_design_tokens.py`가 첫 `:root` 블록을 읽는다). 화면 규칙과 `main.ts` 템플릿은 `--adm-*`만 쓴다.

## 2. 색의 역할
| 색 | 토큰 | 쓰는 곳 |
|---|---|---|
| 테라코타 | `--adm-clay`, `-text`, `-soft` | **처리할 일**: 대기 건수 배지, 홈 판의 큰 숫자, 환경 배지, "검토 대기" 칩 |
| 짙은 새싹 초록 | `--adm-accent`, `-text`, `-soft` | **기본 버튼**(화면마다 하나), 정상 상태 칩, 브랜드 아이콘 |
| 빨강 | `--adm-danger`, `-soft` | **되돌릴 수 없음**: 폐기·반려·거절·철회 버튼, 오류 알림 |
| 올리브 | `--adm-olive` | 진행 막대 같은 보조 표시(3D 장면의 식물 색과 같은 계열) |
| 크림·갈색 | `--adm-bg`, `--adm-surface`, `--adm-text`, `--adm-muted`, `--adm-line*` | 바탕, 종이, 글자, 구분선 |

활성 방 띠는 글자색(`--adm-text`)을 바탕으로 쓰는 진한 알약이다. 파랑(`--adm-focus`)은 키보드 초점 표시에만 쓴다. 입력칸·선택 상자 테두리는 `--adm-field-border`(바탕·종이·보조 바탕 모두에서 3:1 이상)를 쓰고, 표 머리선·종이 가장자리 같은 장식 선은 `--adm-line-strong`을 쓴다.

## 3. 글꼴 (Google Fonts에서 고르고, 파일은 앱과 함께 배포 · CDN 없음)
- 제목(화면 제목, 방 이름, 홈 헤드라인, 모달 제목, 3D 벽 글씨와 큰 숫자): **Hahmlet** — `"Hahmlet Variable", "Noto Serif KR", "Batang", "바탕", "AppleMyungjo", serif` (`--adm-serif`)
- 본문·표·버튼: **Noto Sans KR** — `"Noto Sans KR Variable", "Noto Sans KR", "Pretendard", "Apple SD Gothic Neo", "Malgun Gothic", system-ui, sans-serif` (`--adm-sans`)
- 글꼴 파일은 Fontsource 패키지(`@fontsource-variable/hahmlet`, `@fontsource-variable/noto-sans-kr`, SIL OFL 1.1)로 넣어 빌드 결과에 함께 들어간다(`web/src/fonts.ts`). 실행 중에 Google 서버에서 받지 않으므로 오프라인에서도 같은 모습이고, 접속 기록이 외부로 나가지 않는다. 라이선스 전문은 `web/public/licenses/`.
- 한글은 글자 범위별 작은 파일로 나뉘어 있어 화면에 쓰인 글자의 파일만 받는다. 3D 벽처럼 캔버스에 그리는 글씨는 쓰인 글자를 먼저 받아 둔 뒤 다시 그린다(`scene.ts`의 `noteGlyphs`).
- 고른 이유(2026-12-07 비교): Gowun Batang·Nanum Myeongjo는 굵은 글씨가 가늘어 벽의 큰 숫자·제목이 약해 보였고, Noto Serif KR은 무난하지만 딱딱했다. Hahmlet은 굵기가 100~900으로 자유롭고 굵게 써도 작은 크기에서 잘 읽힌다. 본문은 표·숫자가 많아 가장 또렷한 Noto Sans KR로 했다(IBM Plex Sans KR·Gothic A1과 비교).
- 한글 줄바꿈은 `word-break: keep-all`.

## 4. 화면 구성 (2D, ADM-ROOM-01)
- 머리글: 새싹 아이콘 + "생각쑥쑥 관리실", 오른쪽에 환경 배지(운영이 아닐 때만), 이메일, 테마 버튼, 로그아웃. 700px 이하에서는 아이콘만 남는다.
- 아래 방 띠: 홈 · 가입 요청 · 학교 신청 · 게임 검토 · 학교 · 초대 코드 · 감사 이력. 대기 건수는 테라코타 배지(보조 기술에는 탭 이름에 "3건 대기"로 읽힌다). ←/→/Home/End로 이동한다.
- 방 내용은 '벽에 걸린 종이' 한 장(`.wall-panel`)에 담는다. 맨 위에 방 이름(세리프)과 한 줄 설명.
- 홈: 처리할 일 N건 헤드라인과, 방으로 가는 판(가입 요청·학교 신청·게임 검토·학교·초대 코드).

## 5. 3D 관리실 구조 요약 (ADM-ROOM-03에서 채운다)
- (작성 예정) 일곱 벽, 정면은 홈, 카메라 회전, 종이 위 HTML 자리 맞추기, WebGL이 없을 때의 2D 대체.
- 3D가 켜지면 `body.room-3d`가 붙고 머리글은 투명 바탕으로 바뀐다(2D에서는 `--adm-bg` 바탕과 아래 줄).
