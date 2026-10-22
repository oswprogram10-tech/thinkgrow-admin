# 0단계 환경 준비 및 기준선 점검 보고서 (Stage 0 Baseline)

- 작성 일시: 2026-10-22
- 작성자: 생각쑥쑥 구현 에이전트
- 대상 프로젝트: 생각쑥쑥 학교·초대 코드 관리자 (ThinkGrow Admin)

---

## 1. 폴더 위치 및 Git 기준 정보

| 구분 | 경로 | Git 상태 및 기준 커밋 | 원격(origin) URL | 비고 |
|---|---|---|---|---|
| 원본 작업 폴더 (읽기 전용 참조) | `C:/Users/oswtv/Documents/Codex/2026-10-14/referenced-chatgpt-conversation-this-is-an-2/work/졸업 작품 임시.01/` | HEAD: `8e270f302ae7aa07bf990bb310f0080d39eaabb3`<br>추적 소스 변경 없음 (Clean)<br>미추적 파일: `scripts/server_game_lifecycle.tmp.json` (보존) | `https://github.com/oswprogram10-tech/school-class-allinone-platform` | 원본 수정 없음, 보존 유지 |
| 연동 체크아웃 | `C:/Users/oswtv/Documents/Codex/thinkgrow-platform-integration/` | HEAD: `8e270f302ae7aa07bf990bb310f0080d39eaabb3`<br>Git 추적 소스만 복제 완료<br>미추적 파일 없음, Clean 상태 | `https://github.com/oswprogram10-tech/school-class-allinone-platform` | 로컬 원본을 푸시 대상으로 남기지 않고 GitHub 원격으로 설정됨 |
| 새 관리자 프로젝트 | `C:/Users/oswtv/Documents/Codex/thinkgrow-admin/` | 새 로컬 Git 저장소 초기화 (`git init`) 완료<br>원격 없음, 커밋 없음 | 없음 (로컬 전용) | 독립 웹 애플리케이션 및 API 구현 폴더 |

---

## 2. 런타임 및 개발 도구 사용 가능 여부

| 도구 | 버전 | 확인 결과 | 비고 |
|---|---|---|---|
| Git | 2.55.0.windows.5 | 사용 가능 | 로컬 저장소 조작 가능 |
| Python | 3.12.9 | 사용 가능 | 계획서 권고 버전(3.12)과 일치, 가상환경 구성 예정 |
| Node.js | v24.16.0 | 사용 가능 | 프런트엔드 TypeScript / Vite 구동 및 빌드 가능 |
| npm | 11.13.0 | 사용 가능 | 의존성 관리 가능 |
| Java | 1.8.0_471 (Java HotSpot 64-Bit) | 설치 확인 | Firebase 에뮬레이터 구동에 사용 |
| Firebase CLI | 15.34.0 | 사용 가능 | 로컬 demo 에뮬레이터 실행 가능 |

*참고: 자격 증명, 서비스 계정 키 파일, 환경변수의 비밀값은 일체 포함되지 않았습니다.*

---

## 3. 원본 상태 보존 및 의존성 격리 확인

1. **원본 임시 폴더 보존**:
   - `scripts/server_game_lifecycle.tmp.json`은 삭제·수정·이관하지 않고 원본 경로에 그대로 보존되었습니다.
   - 원본 저장소 내에 새 관리자 프로젝트 폴더를 생성하지 않았습니다.
2. **연동 체크아웃 격리**:
   - `git clone`을 통해 Git으로 추적된 소스만 가져왔으며 원본의 미추적 파일이나 런타임 캐시는 복사되지 않았습니다.
   - `origin` 원격 주소를 `https://github.com/oswprogram10-tech/school-class-allinone-platform`으로 재설정하여 원본 로컬 디렉터리를 가리키지 않습니다.
   - 0~1단계에서는 연동 체크아웃의 제품 코드를 일체 수정하지 않습니다.
3. **코드 및 계약 격리**:
   - 새 관리자 프로그램(`thinkgrow-admin`)과 연동 체크아웃(`thinkgrow-platform-integration`) 간에 서로의 소스를 직접 import하는 경로 의존성을 생성하지 않습니다.
   - 상호 운용에 필요한 스키마 및 API 계약은 `contracts/` 디렉터리에 버전 고정 사본으로 관리합니다.
