# ThinkGrow Admin — Stage 6–7 진행 상태

기준일: 2026-10-22

## 최종 운영 갱신 (한국 시각 19:06)

- 별도 관리자 Hosting/API와 전용 Firestore `thinkgrow-school-registry`, DB 한정 IAM, 초기 관리자 등록·사용자 직접 로그인 완료.
- 교사 Hosting `97adfeb39333b8b7` 및 API `think-grow-api-00030-6rt` 100% 활성화 완료.
- 학교 코드·신청·관리자 승인·교사 가입·로그인·소속과 직접/Hosting 보호 경계·세션 철회까지 운영 검사 51개 통과.
- 합성 Auth·시험 문서 14개 정리·부재 재확인 완료. 실제 학교 정책·학생 자료는 변경하지 않음.
- 실패한 첫 활성화의 결과도 보존하고, 새 revision 대신 과거 준비 revision을 선택하던 배포 도구를 보완했다.
- 상세 근거: 교사 연동 저장소 `docs/school-signup-release-2026-10-22.md`, `docs/live-school-signup-release-2026-10-22.json`.
- 아래는 초기 배포 전 기록이다. 현재 운영 상태에는 이 갱신을 우선한다. 이번 후속 소스·검증 도구·문서 변경의 GitHub 커밋·푸시는 아직 하지 않았다.

## 판정

- **5단계 로컬 통합 수용시험:** 통과. demo Firebase Auth/Firestore와 로컬 브라우저만 사용했다. 관리자 로그인 → 학교·초대 코드 → 교사 신청 → 관리자 승인 → 가입 완료 → 최초 설정 → 학교 연결 학급 생성 흐름을 검증했고 합성 데이터와 임시 산출물은 시험 종료 시 정리했다.
- **6단계:** 로컬 CI·배포 전 준비 완료. GitHub 원격 `oswprogram10-tech/thinkgrow-admin`은 Private이며 `main`에 초기 코드와 진행 문서가 푸시됐다(최초 코드 `fdb935d`, 상태 갱신 `f414bd7`). 푸시 트리거 CI 결과는 현재 연결 도구가 PR 실행만 조회해 확인되지 않았다. Firebase에는 기본 교사 사이트만 있고 별도 관리자 Hosting site는 아직 없다. Cloud Run 서비스 조회는 미확정이며 운영 배포는 하지 않았다.
- **7단계:** 합성 로컬 흐름은 5단계 시험에서 확인했으나 운영 주소의 합성 운영 시험, 최초 관리자 등록, 가입 방식 전환 및 인계는 아직 완료되지 않았다.

## 이번에 준비한 변경

- `.github/workflows/ci.yml`: Python 3.12 API/계약 시험, Node 20 UI 보안시험, Vite 프로덕션 빌드를 수행하는 최소 권한 CI.
- `Dockerfile`, `.dockerignore`: API 컨테이너의 비루트 실행과 불필요 파일 제외.
- `firebase.json`, `.firebaserc.example`: 관리자 전용 `admin` Hosting target과 `thinkgrow-admin-api` Cloud Run rewrite 골격. 실제 site ID는 미설정.
- `deploy/README.md`: 운영 리소스 확인·최초 관리자 등록·배포 순서와 비밀값 경계.
- CI에 API 컨테이너 이미지 빌드 검사를 추가했다. 배포는 자동화하지 않았다.
- `tests/test_repository_isolation.py`: 플랫폼 연동 저장소가 깨끗해야 한다는 잘못된 전제를 제거했다. 두 체크아웃의 분리만 검증하며, 별도 체크아웃이 없는 CI에서는 로컬 경로 의존 검사를 건너뛴다. 기존 연동 저장소 변경은 수정·복구하지 않았다.

## 검증 기록

- 통과: 계약·보안 헬퍼·페이지네이션·저장소 분리 시험 **25건**.
- 통과: 관리자 웹 UI 이스케이프 보안 시험.
- 통과: 관리자 웹 TypeScript 검사 및 프로덕션 빌드.
- 통과: `api`, `scripts`, `tests` Python 문법 컴파일 검사.
- 통과: `firebase.json`, `.firebaserc.example` JSON 구문 검사.
- 통과: 저장소 내 API 키·개인키 형태 문자열 검사에서 알려진 패턴 미발견.
- 미완료: 로컬 Docker CLI가 없어 컨테이너 이미지는 빌드하지 못했다. GitHub CI에서 빌드하도록 구성했다.
- 미완료: FastAPI `TestClient`를 사용하는 API 단위시험은 이 Windows 실행 환경에서 최소 `/health` 요청도 응답하지 않아 완료할 수 없었다. 단순 FastAPI 앱에서도 동일 현상이 재현되었다. 제품 회귀 실패라고 단정하지 않으며, 새 Linux GitHub Actions CI의 결과로 확인해야 한다.
- Stage 5 전체 브라우저 시험은 이전 실행 보고를 기준으로 통과 상태다. 이번 실행에서 재실행하지 않았다.

## 원격 작업을 막는 항목

1. GitHub 원격 저장소는 **Private**로 확인됐고 초기 코드가 `main`에 푸시됐다.
2. 푸시로 시작된 GitHub Actions CI의 최종 상태를 연결 도구에서 조회하지 못했다. 연결 도구는 PR 트리거 실행만 반환했다.
3. Firebase Hosting 조회는 성공했으며 현재 `schoolclassscorecheck` 기본 사이트만 확인됐다. 관리자 전용 Hosting site는 없다. Firebase CLI의 업데이트 설정 파일 쓰기 권한 오류로 명령 종료 코드는 2였으나, 응답의 사이트 목록은 성공 상태였다. Cloud Run 서비스 조회는 이번 실행에서 확정하지 못했다. 어떤 Firebase/Cloud Run 자원도 변경하지 않았다.
4. 새 운영 서비스의 첫 관리자 UID는 아직 지정되지 않았다. 실제 관리자 계정 UID를 등록하기 전에는 관리자 프로그램 운영 로그인을 안전하게 검증하거나 가입 전환을 활성화할 수 없다.
5. `thinkgrow-platform-integration`에는 가입 연동·학교 소속·시험 코드의 미커밋 변경이 있다. 원격은 기존 `school-class-allinone-platform`의 `codex/integrate-remote-main-20261019` 브랜치를 추적한다. 이번 작업에서 이 변경을 커밋·푸시하지 않았다.

## 다음 실행 순서

1. 푸시 트리거 CI의 테스트·이미지 빌드 결과를 GitHub Actions에서 확인하고, 실패 시 원인을 수정·재검증한다.
2. Firebase/GCP 자원을 읽기 전용으로 확인하고 관리자 전용 고유 Hosting site와 `thinkgrow-admin-api`의 서비스명·리전·IAM·Secret Manager·비용 경계를 정한다. 생성·배포 전 실제 대상과 비용을 확정한다.
3. 별도 관리자 Hosting 및 Cloud Run을 준비·점검 배포한다. 교사 사이트/기존 API 대상을 덮어쓰지 않는지 검증한다.
4. 운영 Auth의 최초 관리자 UID를 신뢰된 절차로 등록하고 권한 차단·로그인을 확인한다.
5. 별도 승인된 시험 정책 아래 운영 합성 학교·초대 코드·교사 신청을 생성해 흐름을 검증한다. 영구 잠금·삭제 불가 데이터가 생기지 않도록 사전 확인하고, 합성 데이터 정리 결과까지 확인한다.
6. 운영 합성시험과 기존 교사 로그인·수업 회귀가 모두 통과한 후 신규 가입을 학교 코드 + 관리자 개별 승인 방식으로 전환하고 결과를 인계한다.

## 변경 금지 경계

- Firebase/GCP 운영 조회·생성·배포, 실제 가입 방식 전환은 하지 않았다.
- 기존 플랫폼 저장소의 변경을 덮어쓰거나 되돌리지 않았다.
- 실제 학교·교사·학생 데이터를 생성·수정·삭제하지 않았다.

