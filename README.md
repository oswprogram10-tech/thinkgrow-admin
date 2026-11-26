# 생각쑥쑥 학교·초대 코드 관리자 (ThinkGrow Admin) — 0~1단계

생각쑥쑥 학교 등록 및 초대 코드 관리, 교사 가입 승인 요청 심사를 담당하는 독립 웹 프로그램입니다.  
본 프로젝트는 기존 서비스(`졸업 작품 임시.01`)와 완전히 독립된 별도 Git 저장소 및 개발 환경으로 구성되었습니다.

---

## 1. 디렉터리 구조

```text
thinkgrow-admin/
  README.md                 프로젝트 개요, 실행 및 시험 안내서
  .gitignore                보안 키, 가상환경, 빌드 산출물 제외 규칙
  .env.example              환경 변수 설정 예시
  firebase.json             로컬 Firebase 에뮬레이터 포트 설정
  pytest.ini                파이썬 테스트 설정
  requirements.txt          백엔드 Python 3.12 의존성 목록
  api/                      FastAPI 기반 관리자 백엔드 API
    app.py                  FastAPI 애플리케이션 엔트리포인트 및 보안 미들웨어
    config.py               환경 변수 설정 및 Firebase Admin 초기화
    auth/                   관리자 인증, 세션 검증, CSRF 토큰 발급/검증
    models/                 Pydantic 스키마 및 예외 모델
    repositories/           Firestore adminUsers, adminSessions 접근 계층
    routes/                 세션, 헬스체크, 미구현 라우트
  web/                      TypeScript + Vite 기반 독립 관리자 프런트엔드
    index.html              단일 페이지 애플리케이션 HTML
    package.json            Node.js 의존성
    vite.config.ts          Vite 설정 (포트 5173, API 프록시)
    src/
      main.ts               화면 렌더링 및 뷰 상태 관리
      auth.ts               Firebase Auth 로그인 및 로그아웃
      api.ts                API 통신 및 CSRF 토큰 자동 처리
      style.css             관리자 UI 스타일
      types.ts              타입 정의
  contracts/                학교·코드·가입 승인·소속 데이터 계약 및 상태 전이 규격
  scripts/                  초기 관리자 명부 등록 CLI 도구
  tests/                    단위 및 에뮬레이터 통합 테스트
  docs/                     계획서 및 단계별 인계 보고서
    implementation-plan-v1.1.md
    handoffs/
      stage-00-baseline.md  0단계 환경 기준선 점검 보고서
      stage-01-report.md    1단계 구현 및 검증 결과 보고서
```

---

## 2. 사전 요구사항

- **Python**: 3.12.x
- **Node.js**: v20 이상 (현재 검증: v24.16.0)
- **npm**: v10 이상 (현재 검증: 11.13.0)
- **Java**: JRE/JDK 21 이상 (Firebase CLI 15.34+ 에뮬레이터 구동 시 필요)

---

## 3. 설치 및 개발 환경 구성

### 3.1 백엔드 가상환경 및 패키지 설치
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin

# 가상환경 생성
python -m venv .venv

# 의존성 설치
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3.2 프런트엔드 패키지 설치
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin/web
npm install
```

### 3.3 환경 변수 설정
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin
Copy-Item .env.example .env
```
필요에 따라 `.env` 파일 내 `FIREBASE_PROJECT_ID`, `ALLOWED_ORIGINS` 등을 조정합니다.
로컬 에뮬레이터는 `FIRESTORE_DATABASE_ID=(default)`를 사용합니다. 운영 관리자 API는 수업 자료 DB와 분리된 `FIRESTORE_DATABASE_ID=thinkgrow-school-registry`를 사용합니다. 교사 계정 확인은 `TEACHER_DIRECTORY_URL`과 `TEACHER_DIRECTORY_SERVICE_ACCOUNT_EMAIL`로 지정한 인증된 서버 API만 이용하며, 교사 자료 DB를 직접 조회하지 않습니다.

---

## 4. 로컬 개발 서버 실행

### 4.1 백엔드 API 서버 실행 (포트: 8000)
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin
.\.venv\Scripts\uvicorn.exe api.app:app --host 127.0.0.1 --port 8000 --reload
```
- 상태 확인: `GET http://127.0.0.1:8000/health`
- 관리자 세션 API: `http://127.0.0.1:8000/api/admin/session`

### 4.2 프런트엔드 개발 서버 실행 (포트: 5173)
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin/web
npm run dev
```
- 브라우저 접속 주소: `http://localhost:5173`
- `/api` 호출은 `http://127.0.0.1:8000`으로 자동 프록시됩니다.

---

## 5. 프런트엔드 프로덕션 빌드
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin/web
npm run build
```
산출물은 `web/dist/` 디렉터리에 생성됩니다.

---

## 6. 테스트 실행

### 6.1 단위 테스트 및 스키마 검증 (Mock Suite)
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin
.\.venv\Scripts\pytest.exe -v
```
- 단위 테스트 및 스키마 검증: `tests/test_admin_auth_api.py`, `tests/test_contracts.py`, `tests/test_security_helpers.py`
- 저장소 분리 및 격리 검증: `tests/test_repository_isolation.py`

### 6.2 실제 demo Firebase 에뮬레이터 통합 테스트 (Live Emulator Suite)
Firebase CLI 15.34+ 에뮬레이터 구동을 위해 프로세스 로컬로 Java 21을 지정하여 실행할 수 있습니다:
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin
$env:JAVA_HOME = "C:\Users\oswtv\Documents\Codex\2026-10-14\referenced-chatgpt-conversation-this-is-an-2\work\졸업 작품 임시.01\tmp\firebase-runtime\java21\jdk-21.0.12.1+1-jre"
$env:PATH = "$env:JAVA_HOME\bin;" + $env:PATH

firebase emulators:exec --project demo-thinkgrow-admin --only auth,firestore ".\.venv\Scripts\pytest.exe -v"
```

### 6.3 프런트엔드 UI 이스케이프 및 빌드 테스트
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin/web
npm test
npm run build
```

---

## 7. 초기 관리자 명부 등록 도구

신뢰된 환경에서 대상 Firebase Auth UID를 명시하여 관리자 권한을 부여합니다:
```powershell
cd C:/Users/oswtv/Documents/Codex/thinkgrow-admin
.\.venv\Scripts\python.exe scripts/provision_admin.py --uid "<FIREBASE_AUTH_UID>" --email "admin@thinkgrow.app" --permissions "all"
```
*주의: 실제 운영 프로젝트에 적용하기 전 환경 변수와 대상을 확인하십시오.*

### 게임 검토 권한 (`games.review`)

교사가 온라인에 제출한 정적 게임의 승인·거절·승인 철회는 `games.review` 권한이 있는 관리자가 "게임 검토" 탭에서 합니다. 이 사이트는 교사 서비스의 `POST /api/internal/admin/game-reviews`를 관리자 API의 Cloud Run 서비스 계정 인증으로 부르고, 검토한 관리자의 UID를 함께 보냅니다. 결정(승인·거절·철회)은 최근 로그인을 요구하고 `adminAuditLogs`에 시작·실패·성공이 남습니다. 기존 관리자 계정에는 이 권한이 자동으로 생기지 않으므로 `provision_admin.py --permissions`로 추가해야 합니다. 관리자가 교사 계정과 같은 Firebase 계정으로 직접 제출한 게임은 검토할 수 없습니다.

### 교사 가입 승인은 학교 관리자가 합니다

교사 가입 신청의 승인·반려·승인 취소와 교사 소속 정지·복구는 각 학교의 학교 관리자가 교사 서비스의 학교 관리자 화면에서 합니다. 교사 서비스가 서비스 계정 인증으로 `POST /api/internal/school-admin/...`를 부르고, 신청이나 소속이 그 학교 것이 아니면 찾을 수 없다고 답합니다. 결정한 사람은 `school_admin:<학교 관리자 ID>`로 기록됩니다. 운영자는 "가입 요청함"에서 진행 상황만 볼 수 있고, `join_requests.decide` 권한은 더 이상 쓰이지 않습니다.

### 기존 교사 계정 소속 연결

학교의 "소속 교사" 창에서 교사 식별자로 미리보기를 한 뒤 확정하면 학교 명부에 소속이 생깁니다. 확정하면 교사 서비스(`POST /api/internal/admin/teachers/{teacher_id}/membership`)에도 같은 소속이 반영되어, 교사가 다시 로그인하면 학교가 보입니다. 교사의 기존 학급은 옮기지 않습니다. 교사 서비스 반영이 실패해도 학교 명부의 연결은 유지되며, 이때는 "교사 앱에 다시 반영"을 누릅니다(소속 교사 목록 active 줄의 더보기 메뉴에도 있습니다. `POST /api/admin/membership-links/sync`, `schools.write`와 최근 로그인 필요).

### 학교 신청과 승인

학교는 교사 서비스의 공개 신청 화면에서 학교 이름·지역·학교 관리자(신청자) 이름·이메일로 이용을 신청합니다. 교사 서비스가 `POST /api/internal/school-applications`로 넘기고, 운영자는 "학교 신청" 탭에서 승인하거나 반려합니다(`schools.read`로 조회, `schools.write`와 최근 로그인으로 결정). 승인하면 학교를 만들고 신청자를 학교 관리자로 지정해 비밀번호 설정 링크를 보여 줍니다. 링크는 운영자가 신청자에게 직접 전달합니다. 관리자 지정이 실패하면 신청은 대기 상태로 남고, 다시 승인하면 이미 만든 학교를 그대로 씁니다. 학교 삭제는 학교 상태를 "보관됨"으로 바꾸는 것이고, 학교 관리자 해제는 학교 관리 탭의 비활성화를 씁니다.

---

## 8. 보안 및 설계 원칙

1. **호스트 전용 `__session` 쿠키**: Firebase Hosting에서 Cloud Run으로 프록시되는 `__session` 쿠키를 사용하며 `Domain` 속성을 생략하여 호스트 전용으로 유지합니다. 운영 모드에서는 `Secure`, `HttpOnly`, `SameSite=Strict`, `Path=/`를 적용합니다.
2. **세션 목적(`purpose: admin`) 분리**: 동일 프로젝트의 교사/학생 계정 세션 쿠키를 전달하더라도 `adminSessions`에 `purpose: admin`으로 등록된 유효한 세션이 없으면 401로 차단합니다.
3. **즉각적 권한 무효화**: 관리자 계정(`adminUsers/{uid}.active`)이 비활성화되면 이미 발급된 활성 세션도 다음 요청 시 즉시 차단(403)됩니다.
4. **CSRF 토큰 헤더 검증**: Hosting 특성상 커스텀 쿠키가 백엔드로 전달되지 않으므로, 세션 생성 시 발급된 CSRF 토큰을 요청 헤더(`X-CSRF-Token`)로 전송받아 서버 세션 내 해시값과 일치 검증합니다.
5. **민감 정보 비노출**: 모든 인증/세션 응답에 `Cache-Control: no-store`를 적용하며 비밀번호, 토큰 원문, 내부 메모는 오류 응답이나 로그에 출력되지 않습니다.
