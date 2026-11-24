# ADM-ROOM-03 3D 관리실: 일곱 벽, 홈 판, 벽으로 몸 돌리기

## 목표
로그인 뒤 화면을 3D 관리실로 바꾼다.
- 카메라는 방 가운데에 선다.
- 탭을 고르면 그 방의 벽 쪽으로 몸을 돌린다. 멈추면 벽에 걸린 종이 위에 지금의 탭 내용(01·02의 HTML)이 꼭 맞게 뜬다.
- 정면 벽(홈)에는 처리할 일 판이 봉에 걸려 있고, 판을 누르면 그 벽으로 돈다.
- WebGL이 안 되면 01·02의 2D 화면이 그대로 나온다.

ADM-ROOM-02가 합쳐진 `main`에서 시작한다. **시안 스크립트가 거의 정답이다.** `docs/design/drafts/admin-room-2026-11-24.html`의 `<script type="module">`(`start()`)을 TypeScript 모듈로 옮기고, 아래 결정대로 실제 앱에 잇는다.
- 시안을 돌려 보려면 `D:\ThinkGrow-Work\design-drafts\admin-solano-2026-11-24.html`을 연다.
- 시안 사진은 `docs/ui-screens/ADM-ROOM-draft/`에 있다.

## 라이브러리 비교 (AGENTS.md)
- **고른 것: three.js 0.170.0(`three` npm, MIT).** 시안이 이 버전으로 만들어졌다. 활발히 관리되고, 플랫폼 저장소 교사 화면(`cloud/site/vendor/three`)도 이미 쓴다.
- CSS 3D transform만 쓰는 방법은 빛과 그림자(햇살, 창틀 그림자)를 낼 수 없어서 뺐다.
- Babylon.js는 크기가 훨씬 커서 뺐다.
- `package.json`에는 정확한 버전 `"three": "0.170.0"`을 넣고, 타입은 `@types/three@0.170.0`(devDependency)로 넣는다.
- 작업 보고에 위 비교를 한 줄로 남긴다.

## 구현 결정
1. **파일 구조**(새 폴더 `web/src/room/`)
   - `rooms.ts`: 순수 계산만, three를 쓰지 않는다.
     - `ROOM_ORDER = ['home','join_requests','school_applications','game_reviews','schools','invites','audit']`(01의 띠 순서)
     - `visibleRooms(canReadSchools, canReviewGames)`: 권한 없는 방은 빼서 N=5~7
     - `yawFor(index, n)`, `shortestDelta(fromYaw, toYaw)`(−π~π), `nearestIndex(yaw, n)`
     - `travelMs(delta, step, reduceMotion)` = `reduceMotion ? 0 : Math.min(1300, 600 + 220 × |delta|/step)`. 시안보다 짧게 잡는다. 하루에 여러 번 오가는 화면이라서다. 상수는 맨 위에 이름을 붙여 둔다.
     - `isNarrow(w, h)` = `w / h < 0.85`
     - `fovFor(aspect, narrow, apothem)`: 시안 `resize()`의 needW/needH 계산 그대로
   - `scene.ts`: 시안 `start()`를 옮긴다.
     - `three`를 `import * as THREE from 'three'`로 쓰되, 이 파일 전체는 `main.ts`에서 **동적 import**로만 부른다. 그래야 로그인 화면과 2D 경로에는 three가 실리지 않는다(Vite가 따로 덩어리를 만든다).
     - 내보내는 것: `createRoom(canvas, hooks) → RoomHandle`
       - `hooks`: `onArrive(room, rect | null)`, `onLeave()`, `onPick(room)`
       - `RoomHandle`: `setRooms(rooms)`, `setCounts({join_requests, school_applications, game_reviews, schools, invites})`, `go(room, {instant?})`, `step(±1)`, `applyTheme()`, `resize()`, `destroy()`
   - `stage.ts`: 아래 3·4의 일. three를 쓰지 않는다. `main.ts`와 `scene.ts` 사이를 잇는다.
2. **장면**(시안과 같게)
   - 정다각형 방: 벽은 N개, 가운데에서 벽까지 거리 `A = 12.5`
   - 0번 벽(홈)
     - 놋쇠 봉에 판을 건다. 판 수는 보이는 대기 방 수(1~3)다. 판 간격은 수에 맞춰 가운데 정렬한다.
     - 낮은 선반에 액자 2개(등록 학교, 쓰는 초대 코드)
     - 새싹 화분 3개, 벽 글씨 '관리실', 창틀 그림자(보이지 않는 그림자 막대)
   - 나머지 벽: 세리프 방 이름 + 띄어 쓴 작은 부제(시안 `SUBS`) + 위아래 나무 막대가 달린 종이 + 못 두 개와 곧은 끈 + 화분 하나
   - 판·액자·방 이름·부제의 글은 캔버스로 그리고, 실제 건수와 실제 방 이름을 넣는다. 건수가 바뀌면 `setCounts`가 해당 판만 다시 그린다.
   - 빛
     - 밝음: 해(그림자 2048), 반구광, 뒤쪽 보조광
     - 어둠: 달빛, 보고 있는 벽 앞을 따라가는 등불, 0번 벽 오른쪽 전등(넓은 화면만)
   - 좁은 화면(`isNarrow`): 봉을 숨기고 판을 못에 세로로 하나씩 건다. 0번 벽 글씨와 바닥 화분은 숨기고, 종이는 세로형 5.9×8.7로 바꾼다.
   - 렌더 품질: `pixelRatio ≤ 2`, ACES 톤 매핑, PCFSoft 그림자
   - 렌더는 필요할 때만 한다. 카메라가 움직이거나, 홈에서 판이 흔들리거나, 마우스가 움직이거나, 크기·테마가 바뀔 때다. 다른 벽에 멈춰 있으면 그리지 않는다(시안 `needRender`).
   - 탭이 숨겨지면 루프를 멈춘다.
3. **HTML 종이 자리 맞추기**
   - 카메라가 벽 앞에 멈추면 `scene.ts`가 종이 네 모서리를 화면 좌표로 바꿔 `onArrive(room, rect)`를 부른다(시안 `announceArrival`).
   - `stage.ts`는 그 값을 `document.documentElement`의 CSS 변수 `--sheet-left/top/width/height`(px)에 넣고 `body`에 `room-arrived`를 단다. 움직이기 시작하면(`onLeave`) `room-arrived`를 뗀다.
     - 이유: `render()`가 `#tab-content`를 매번 새로 만들므로, 자리를 요소가 아니라 루트 변수에 둔다.
   - CSS(`body.room-3d`일 때만)
     - `#tab-content.wall-panel`은 `position: fixed; left/top/width/height: var(--sheet-*)`이다. `overflow: auto`, 모서리 3px, 그림자 없음.
     - `opacity`는 0 → `.room-arrived`에서 1(0.28s, 줄인 동작이면 바로). 안 보일 때는 `pointer-events: none`이다.
     - 01의 2D 종이 장식(테두리 막대)은 3D 경로에서 끈다. 3D 막대가 대신한다.
     - 방 이름 `h2.room-title`은 벽에 그려져 있으므로 3D 경로에서는 화면에서 숨기고(sr-only) 읽기용으로만 남긴다.
   - 홈(3D 경로)
     - `.card-grid` 판 카드들은 sr-only로 남긴다(키보드·화면 낭독용, 시험도 찾는다).
     - 왼쪽 위에 `.home-overlay`(머리말 + 헤드라인 "처리할 일 N건")만 보인다. 판 카드 버튼에 초점이 가면 보이게 한다(시안 `.todo:focus-within`).
   - 3D 종이의 바탕은 `MeshBasicMaterial`이고, 색은 `--adm-surface`와 같은 값이다. 멀리서는 연한 줄만 보인다(시안 그대로). 그래서 HTML이 나타날 때 이음새가 보이지 않는다.
4. **앱에 잇기**(`stage.ts` + `main.ts`)
   - `web/index.html`의 `#app` 앞에 `<canvas id="room-stage" aria-hidden="true" hidden></canvas>`를 둔다. `render()`가 지우지 않는 자리다.
   - 로그인 뒤 처음 대시보드를 그릴 때 `stage.start()`를 부른다.
     - WebGL2 또는 WebGL 컨텍스트를 만들 수 있는지 먼저 본다.
     - 되면 `import('./room/scene')`을 불러 `body.room-3d`를 달고 캔버스를 보인다.
     - 실패하면(컨텍스트 없음, import 실패) 아무것도 하지 않는다. 2D가 그대로 남는다.
   - 로그아웃, 로그인 화면, 세션 만료 때는 `destroy()`를 부르고, 캔버스를 숨기고, `body.room-3d`와 `room-arrived`를 뗀다.
   - `showTab(tab)`과 띠 클릭에서 `room.go(tab)`을 부른다. 화면 상태는 지금처럼 `showTab`이 맡는다. 3D는 따라오기만 한다.
   - 3D 쪽에서 판을 누르거나 끌어서 다른 벽에 멈추면 `onPick(room)`이 온다. 이때 `showTab(room)`을 부른다. 같은 방이면 제자리로 다시 맞추기만 한다.
   - 권한과 건수가 바뀌면 `setRooms`/`setCounts`를 부른다. `refreshData()` 뒤에 부르면 된다.
   - 테마 버튼을 누르면 `applyTheme()`을 부른다.
   - 다른 벽으로 가는 길
     - 띠
     - 화면 양옆 `.room-step` 버튼(`aria-label` "왼쪽 벽으로"/"오른쪽 벽으로", 넓은 화면만)
     - 키보드 ←/→: 초점이 입력칸·선택칸·메뉴·대화상자에 있거나, 모달·확인창이 열려 있으면 무시한다. 01의 띠 안 ←/→ 초점 이동과 겹치지 않게, 초점이 띠 안에 있을 때는 띠 쪽 동작이 먼저다.
     - 벽 끌기: 8px 넘게 움직이면 끌기다. 놓으면 가까운 벽으로 간다.
   - 모달·확인창이 열려 있는 동안에는 끌기와 판 누르기를 받지 않는다.
   - `prefers-reduced-motion: reduce`면 돌지 않고 바로 그 벽 앞에 선다. 판 흔들림과 시점 따라가기도 끈다.
   - 시험용 표시: 멈출 때 `document.body.dataset.roomArrived = room`. 움직이는 동안에는 지운다.
5. **크기 예산**
   - 로그인 덩어리(첫 JS)는 지금보다 10KB 넘게 늘지 않는다.
   - three 덩어리의 gzip 크기를 작업 보고에 적는다.
   - three는 필요한 것만 쓴다. `three/examples` addons는 쓰지 않는다.

## 건드리지 말 것
- 01·02의 2D 경로 동작과 모양. 3D가 꺼지면 똑같아야 한다.
- 모달·확인창 구조, 시험이 찾는 id·클래스(01 카드 목록), `api.ts`, `auth.ts`, `session-activity.ts`, `api/`
- 외부 CDN(three는 npm 묶음으로만), 커밋 안 된 두 파일, 배포·푸시

## 테스트
- 새 `web/test-room-layout.mjs`(`rooms.ts`를 TS 변환으로 바로 돌림): `npm test`에 넣는다.
  - `shortestDelta`: 6→0은 +1칸, 0→6은 −1칸
  - `visibleRooms` 권한 조합
  - `nearestIndex` 반올림·순환
  - `travelMs`: 줄인 동작이면 0, 상한
  - `fovFor`: 1280×800은 넓은 화면, 390×844는 좁은 화면 값
- 기존 시험은 2D 경로에서 그대로 통과해야 한다(`--disable-gpu`).
  - `node tests/test_school_admin_ui.js`
  - `npm test`, `npm run build`
  - pytest
- 새 `tests/test_room_3d.js`(Edge, `--use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist`, 합성 응답은 `test_school_admin_ui.js`와 같은 방식)
  - 로그인 상태에서 `body.room-3d`와 `data-room-arrived="home"`
  - 띠 '가입 요청' → `data-room-arrived="join_requests"`. 이때 `#tab-content`의 화면 사각형이 `--sheet-*`와 같고, 창 안에 있고, `opacity` 1이다.
  - → 키로 다음 벽, ← 키로 돌아오기
  - 확인창이 열린 동안 ← 키를 무시한다.
  - 줄인 동작을 흉내 내면(`Emulation.setEmulatedMedia` prefers-reduced-motion) 한 프레임 안에 도착한다.
  - 페이지 오류 0
- 화면 사진(`docs/ui-screens/ADM-ROOM-03/`, swiftshader)
  - 홈, 가입 요청 벽, 학교 벽, 초대 코드 폐기 확인창: 밝게·어둡게 × 1280·390
  - 홈 → 학교 신청으로 도는 중간 3장(시작·가운데·끝, 1280 밝게)
  - 녹화는 만들지 않아도 된다.

## 완료 확인
- [ ] 위 시험 통과, 페이지 오류 0, 기본 대화상자 0
- [ ] 사진 19장. 종이와 HTML 표가 어긋나지 않는다(가장자리 2px 이내). 방 이름이 끈·못에 가리지 않는다.
- [ ] 390px에서 판 세 장과 선반이 머리글·띠 사이에 들어온다. 종이 안 표는 카드 모양이다.
- [ ] GPU를 끈 브라우저에서 01·02 화면과 같다.
- [ ] three 덩어리 gzip 크기와 라이브러리 비교 한 줄을 보고
- [ ] 커밋 1개
