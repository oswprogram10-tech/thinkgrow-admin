# ADM-ROOM-02 화면 안 확인창, 표 줄마다 버튼 하나 + 더보기

## 목표
1. 브라우저 기본 `confirm()`·`alert()`를 관리실 모양의 화면 안 확인창으로 바꾼다.
   - Claude 앱 안 브라우저에서는 기본 확인창이 뜨지 않는다.
   - 위험한 작업은 빨간 버튼으로 보인다.
2. 표의 줄마다 버튼을 하나만 두고, 나머지는 '⋯' 더보기 메뉴에 넣는다.

ADM-ROOM-01이 합쳐진 `main`에서 시작한다. 시안의 `confirmInPage`, `.menu`, `dialog.confirm` 부분을 본다.

## 현재 상태
- 기본 대화상자 4곳(`web/src/main.ts`, main 4aa35a0 기준 행. 01 뒤에는 행이 바뀐다)
  - `alert` 1651행: 코드 복사 실패
  - `confirm` 1680행: 초대 코드 폐기
  - `confirm` 1774행: 학교 관리자 지정
  - `confirm` 1793행: 학교 관리자 권한 해제
- 학교 행: 수정·초대 코드·소속 교사·학교 관리자(권한 있을 때) 버튼 4개(617행~)
- 초대 코드 행: 코드 회전·폐기(709행 근처)
- 학교 신청 행: 승인 버튼 + 반려 사유 입력칸 + 반려 버튼(862~865행)
- 가입 요청 행: '심사' 하나(`.btn-review-request`)
- 게임 검토 행: '검토' 하나(`.btn-review-game`)
- `tests/test_school_admin_ui.js`는 기본 대화상자를 자동으로 수락(`Page.javascriptDialogOpening`)해서 지정과 해제를 지나간다.

## 구현 결정
1. **새 `web/src/confirm-dialog.ts`**
   - 내보내는 함수:
     - `appConfirm(opts): Promise<boolean>`
     - `appConfirmWithInput(opts & { input: { label: string; placeholder?: string; maxLength: number } }): Promise<{ ok: boolean; value: string }>`
     - `appAlert(opts): Promise<void>`
   - `opts`: `{ title: string; text?: string; okLabel?: string; cancelLabel?: string; danger?: boolean; eyebrow?: string }`
   - `<dialog id="app-confirm" class="confirm">` 하나를 `document.body`에 처음 한 번만 붙인다. `#app` 밖에 붙여야 `render()`가 지우지 않는다.
   - 안의 요소 id: `#confirm-eyebrow`, `#confirm-title`, `#confirm-text`, `#confirm-input`(있을 때만), `#confirm-cancel`, `#confirm-ok`
   - 글은 모두 `textContent`로 넣는다. `innerHTML`은 쓰지 않는다.
   - `showModal()`로 연다.
     - 첫 초점: `danger`면 취소, 아니면 확인. 입력칸이 있으면 입력칸.
     - Esc를 누르거나 바탕을 누르면 취소다.
     - 닫으면 열기 전 초점 요소로 초점을 돌려준다.
   - 모양은 시안 `dialog.confirm`을 따른다.
     - 세리프 제목, 머리말 `.eyebrow`
     - `danger`면 머리말이 빨강이고 확인 버튼이 `.btn-danger`, 아니면 `.btn-primary`
     - 폭 `min(440px, 100vw-32px)`
   - `appAlert`은 확인 버튼 하나만 둔다(글 "확인").
2. **바꿀 곳**(동작은 같고 묻는 방식만 바뀜)
   - 코드 복사 실패
     - `appAlert`
     - 제목 "코드를 복사하지 못했습니다", 글 "화면의 코드를 직접 골라 복사해 주세요."
   - 초대 코드 폐기
     - `appConfirm`, `danger`, 머리말 "되돌릴 수 없음"
     - 제목 "<학교 이름> 초대 코드를 폐기할까요?"
     - 글 "이 코드로는 더 이상 가입 신청을 받을 수 없습니다. 이미 가입한 교사에게는 영향이 없습니다."
     - 확인 "폐기하기"
   - 학교 관리자 지정
     - `appConfirm`
     - 제목 "<학교>의 학교 관리자로 지정할까요?"
     - 글 "<이름> (<이메일>)에게 설정 메일이 갑니다."
     - 확인 "지정하기"
   - 학교 관리자 권한 해제
     - `appConfirm`, `danger`
     - 제목 "이 학교 관리자의 권한을 해제할까요?"
     - 글 "해제한 이메일은 다시 지정할 수 없습니다."
     - 확인 "해제하기"
   - 학교 신청 반려
     - 행의 사유 입력칸을 없애고, 반려 버튼을 누르면 `appConfirmWithInput`을 연다.
     - `danger`, 제목 "<학교> 신청을 반려할까요?"
     - 입력칸: 라벨 "반려 사유(선택)", `maxLength` 500
     - 확인 "반려하기"
     - 확인하면 지금과 같은 API에 입력값을 사유로 보낸다.
     - 기존에 입력칸 id(`reasonId`)를 읽던 코드는 dialog 값을 쓰도록 바꾼다.
   - 모달 안에서 확인창을 열면 모달 위에 떠야 한다. `<dialog>`가 맨 위 층에 뜨므로 따로 할 일은 없다. 확인창이 닫힌 뒤 모달 초점이 돌아오는지만 확인한다.
   - 확인창이 열린 동안 백그라운드 새로고침이 화면을 다시 그리지 않게 한다. `userIsEditing()`이 이미 `dialog[open]`을 보지만 `appContainer` 안만 찾는다. `document.querySelector('dialog.confirm[open]')`도 보게 한다.
3. **줄 버튼 정리**(새 공통 함수 `rowMenu(label, items)`가 '⋯' 버튼과 메뉴 HTML을 만든다)
   - 학교 행: 보이는 버튼은 "초대 코드"(지금 `.btn-school-invites`) 하나.
     - '⋯' 메뉴 순서: 정보 수정(`.btn-edit-school`) · 소속 교사(`.btn-school-members`) · 학교 관리자(`.btn-school-admins`, 권한 있을 때)
     - 메뉴 항목도 기존 클래스와 `data-id`를 그대로 단 `<button role="menuitem">`이다. 그래서 기존 이벤트 연결이 그대로 동작한다.
     - 버튼 글 "학교 관리자"는 바꾸지 않는다. 시험이 이 글로 찾는다.
   - 초대 코드 행: 보이는 버튼은 "폐기"(`.btn-revoke-invite`, 테두리만 빨강 `.btn-ghost-danger`). '⋯' 메뉴: 코드 회전(`.btn-rotate-invite`)
   - 학교 신청 행: 보이는 버튼은 "승인"(`.btn-school-app-approve`, 테두리 초록 `.btn-accent`). '⋯' 메뉴: 반려(`.btn-school-app-reject`)
   - 가입 요청, 게임 검토 행: 지금 버튼 하나를 그대로 둔다. 글만 "심사하기", "살펴보기"로 맞추고 `.btn-sm` 테두리 모양으로 바꾼다.
   - '⋯' 버튼
     - 36×36, `aria-haspopup="menu"`, `aria-expanded`, `aria-label="<행 이름> 더보기"`
     - 아이콘은 시안 SVG(r=2.2, 20px)를 쓴다. `.btn-sm.btn-icon`은 `padding:0`이어야 한다. 시안에서 이 값이 빠져 아이콘이 6px로 찌그러졌다.
   - 메뉴(`.menu`, `role="menu"`)
     - `position: fixed`로 띄워 표나 종이 밖으로 나와도 잘리지 않게 한다. 위치는 버튼 기준이다. 아래 공간이 띠(90px) 때문에 모자라면 위로 연다(시안 계산 그대로).
     - 열면 첫 항목에 초점을 준다. ↑/↓로 항목을 옮기고 Esc로 닫는다. 닫으면 '⋯' 버튼으로 초점을 돌린다. 메뉴 밖을 누르거나 스크롤하면 닫는다.
     - 한 번에 메뉴 하나만 연다.
   - 메뉴가 열린 동안 `render()`가 다시 그려 메뉴가 사라지지 않게 한다. 열린 메뉴가 있으면 `userIsEditing()`이 true가 되게 한다.
4. **표 열 정리**: 학교 표에 '교사' 수 열이 있으면 둔다. 없으면 새로 만들지 않는다(API를 바꾸지 않는다).

## 고칠 시험
- `tests/test_school_admin_ui.js`
  - 지정 제출 뒤 `#app-confirm[open]`을 기다려 `#confirm-ok`를 누른다.
  - 해제도 같은 방법으로 처리한다.
  - "학교 관리자" 버튼은 이제 메뉴 안에 있다. 기존 `.find(textContent === '학교 관리자').click()`이 숨은 항목도 누르는지 확인한다. 안 되면 '⋯'를 먼저 연다.
  - 자동 수락 핸들러는 그대로 두되, 기본 대화상자가 한 번이라도 열리면 실패로 센다. 새 단언: `javascriptDialogOpening` 횟수 0.
- 새 `web/test-confirm-dialog.mjs`(`test-session-activity.mjs`처럼 TS를 바로 돌림)
  - 가짜 DOM 대신 jsdom 같은 새 의존성은 넣지 않는다.
  - `confirm-dialog.ts`에서 글을 만드는 순수 함수(예: `confirmViewModel(opts)`)를 따로 내보내서 검사한다:
    - danger면 확인 버튼 클래스가 `btn-danger`이고 첫 초점이 'cancel'이다.
    - 아니면 `btn-primary`이고 첫 초점이 'ok'다.
    - 기본 글자: 확인, 취소
  - `npm test`에 추가한다.
- `web/test-ui-escape.mjs`: 메뉴 항목 글과 확인창 글도 escape되는지(`textContent` 사용) 검사 하나를 더한다. 이 시험의 방식에 맞춰 넣는다.
- `main.ts`에 `confirm(`, `alert(`, `prompt(`가 0건인지 grep으로 확인하는 검사를 `npm test`에 넣는다(짧은 node 스크립트).

## 건드리지 말 것
- API 호출, 순서, 넘기는 값(반려 사유 포함)
- 모달 구조, `.modal-dialog`
- 01에서 정한 토큰·띠·홈
- 커밋 안 된 두 파일, 외부 의존성 추가, 배포·푸시

## 테스트
- pytest, `cd web; npm ci; npm test; npm run build`, `node tests/test_school_admin_ui.js`
- 화면 사진(`docs/ui-screens/ADM-ROOM-02/`, 밝게·어둡게 × 1280·390)
  - 학교 행 '⋯' 메뉴 열림
  - 초대 코드 폐기 확인창(danger)
  - 학교 관리자 지정 확인창(일반)
  - 학교 신청 반려 확인창(입력칸)
  - `capture_admin_screens.js`에 화면 이름을 더한다.

## 완료 확인
- [ ] 위 시험 통과. 기본 대화상자 0회.
- [ ] 사진 16장. 메뉴가 종이·화면 밖으로 잘리지 않는다. 390px에서도 확인창 버튼이 한 줄에 들어가거나 깔끔하게 줄바꿈된다.
- [ ] 키보드만으로 '⋯' 열기 → 항목 고르기 → 확인창 확인·취소가 된다.
- [ ] 커밋 1개
