# FIX-ADM-02 내부 API 시험 우회 조건 강화와 소스맵 배포 중지

## 목표
1. `APP_ENV` 값 하나만으로 교사 서비스 내부 API 인증이 꺼지지 않게 한다.
2. 운영 웹 빌드에 소스맵이 실려 나가지 않게 한다.

## 현재 상태
- `api/auth/internal_service.py:9` — `if settings.app_env == "test": return` 이면 `/api/internal/teacher-applications/*` 인증을 통째로 건너뛴다.
- `web/vite.config.ts:16` — `sourcemap: true`.

## 구현 결정
1. `api/auth/internal_service.py`의 우회 조건을 다음으로 바꾼다.
   ```python
   if (settings.app_env == "test"
           and settings.firebase_project_id.startswith("demo-")
           and _is_loopback(settings.firestore_emulator_host)):
       return
   ```
   - `_is_loopback(host_str)`: 값이 비어 있으면 False, `host:port`에서 host가 `127.0.0.1` 또는 `localhost`면 True. `api/config.py:146-150`의 판정과 같은 규칙.
   - 속성 이름(`firebase_project_id`, `firestore_emulator_host`)은 `api/config.py`에 있는 그대로 쓴다.
   - 시험이 이 우회에 기대고 있다면(예: `tests/conftest.py`), 시험 설정이 이미 demo 프로젝트와 loopback 에뮬레이터를 쓰는지 확인한다. 안 쓰면 시험 쪽 설정을 맞춘다(우회 조건을 다시 느슨하게 하지 않는다).
2. `web/vite.config.ts`의 `sourcemap: true`를 `sourcemap: false`로 바꾼다.

## 건드리지 말 것
- 운영(`production`) 인증 경로(Bearer 토큰 검증, 서비스 계정 이메일 대조)
- `api/app.py`, `web/src/*`, `deploy/README.md`, `school_admin` 관련 미추적 파일

## 테스트 (새 파일 `tests/test_internal_service_bypass.py`)
- `test_bypass_requires_demo_project`: app_env=test, project=실제 이름, 에뮬레이터 loopback → 인증 요구(401 또는 503)
- `test_bypass_requires_loopback_emulator`: app_env=test, demo 프로젝트, 에뮬레이터 없음 → 인증 요구
- `test_bypass_allowed_for_isolated_test`: 세 조건 모두 충족 → 통과
- `monkeypatch.setattr(settings, ...)`로 설정을 바꾸는 기존 방식(`tests/test_school_admin_directory.py:29`)을 따른다.

## 완료 확인
- [ ] `python -m pytest` 전체 통과(무관한 기존 실패는 목록만)
- [ ] `cd web && npm ci && npm test && npm run build` 통과, `web/dist`에 `.map` 파일 없음
- [ ] 커밋 1개
