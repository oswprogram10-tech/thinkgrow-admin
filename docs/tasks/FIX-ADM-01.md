# FIX-ADM-01 만료된 가입 신청이 초대 정원을 계속 잡고 있는 문제

## 목표
승인 유효기간이 지난 `approved`·`completing` 신청이 `reserved_uses`를 계속 차지해 초대 코드 정원이 묶이는 문제를 없앤다. 계약서 `contracts/state-transitions.md`의 `approved → expired`, `completing → expired`(정원 1석 해제), `pending → expired`(정원 영향 없음) 전이를 구현한다.

## 현재 상태
- 만료는 `api/repositories/teacher_applications.py:168-187` `get_teacher_application_status`에서 **화면용으로 계산만** 하고 DB를 바꾸지 않는다.
- `pending` 만료만 `api/repositories/join_requests.py:172-199`(승인 시도 때)에서 기록한다.
- 계약서가 말하는 "시스템 정리 스케줄러"는 없다.

## 구현 결정
스케줄러 대신 **정원이 실제로 필요한 순간에 그 초대 코드의 만료 신청을 먼저 정리**한다(지연 정리). 새 인프라·새 환경 변수·`api/app.py` 수정 없음.

1. `api/repositories/join_requests.py`에 함수를 추가한다.
   ```python
   def expire_stale_requests_for_invite(invite_id: str, db=None, now: Optional[datetime] = None) -> int:
   ```
   - `teacherJoinRequests`를 `where("invite_id", "==", invite_id)`로만 조회한다(복합 인덱스를 새로 요구하지 않도록 상태 필터는 파이썬에서).
   - 대상과 조건:
     - `pending`이고 `request_expires_at <= now`
     - `approved`이고 `approval_expires_at <= now`
     - `completing`이고 `approval_expires_at <= now`이며, 그 신청의 `schoolSignupRequests/{_signup_job_id(req)}` 문서가 없거나 `processing_until <= now`(임대 만료)인 경우만
   - 각 대상마다 **별도 트랜잭션**에서 문서를 다시 읽어 상태·만료 조건을 재확인한 뒤 처리한다(그 사이 바뀌었으면 건너뜀). 처리 방식은 같은 파일의 `revoke_approval`(414줄~)을 그대로 따른다:
     - `capacity_reserved`가 참이면 초대 `reserved_uses = max(0, reserved_uses - 1)`, 초대 `revision + 1`, `updated_at`
     - 신청 `status="expired"`, `capacity_reserved=False`, `revision + 1`, `updated_at`, `public_reason="승인 유효기간이 지났습니다."`(pending은 "신청 유효기간이 지났습니다.")
     - `email_hash`가 있으면 `teacherJoinRequestEmailIndex/{email_hash}` 삭제
     - `record_audit_event(admin_uid="system:join-request-expiry", action="join_requests.expire", target_type="join_request", target_id=..., before_summary={"status": 이전상태, "revision": ...}, after_summary={"status": "expired", "revision": ...}, result="success")` — 기존 호출의 인자 이름·형식을 확인해 맞춘다.
   - 반환값은 만료 처리한 건수.
   - `_signup_job_id`는 `teacher_applications.py:51`에 있다. 순환 import가 생기면 같은 계산을 하는 작은 함수로 옮기거나 지연 import를 쓴다.
2. 호출 위치(트랜잭션 **바깥**, 기존 트랜잭션 시작 전):
   - `approve_join_request`(join_requests.py:117~): 대상 신청 문서를 읽어 `invite_id`를 얻은 직후 `expire_stale_requests_for_invite(invite_id, db=db)`.
   - `create_teacher_application`(teacher_applications.py:91~): 초대 코드에서 `invite_id`를 파싱한 직후 같은 호출.
   - 정리 실패(예외)는 원래 요청을 막지 말고 로그만 남긴다(`logging.getLogger(__name__).warning`, 개인 정보·이메일은 로그에 넣지 않음).
3. `get_teacher_application_status`의 화면용 계산은 그대로 둔다.

## 건드리지 말 것
- 커밋 안 된 작업 파일: `api/app.py`, `web/src/*`, `deploy/README.md`, 그리고 `school_admin` 관련 미추적 파일. 이 브랜치(작업 폴더)에는 없을 수 있다. 있어도 수정하지 않는다.
- 상태 이름·계약서 상태 목록, 기존 승인·반려·승인 취소 로직의 동작.

## 테스트 (새 파일 `tests/test_join_request_expiry.py`, 기존 `tests/mock_firestore.py` 사용)
- `test_expired_approval_releases_reserved_seat`: approved + 만료 → expired, 초대 reserved_uses 1 감소, 이메일 인덱스 삭제, 감사 기록 1건
- `test_expired_pending_does_not_touch_capacity`
- `test_completing_with_active_lease_is_kept`: 임대 유효 → 그대로 completing
- `test_completing_with_expired_lease_is_expired`
- `test_unexpired_requests_untouched`
- `test_approve_frees_capacity_from_expired_approval`: max_uses=1 초대에 만료된 approved 1건이 있을 때 다른 pending 승인이 성공
- `test_create_application_after_expired_approval_succeeds`: 정원이 만료 예약으로 꽉 찬 초대로 새 신청이 접수됨
- `mock_firestore.py`가 필요한 쿼리를 지원하지 않으면 최소한으로 확장한다.

## 완료 확인
- [ ] `python -m pytest` 전체 통과(이번 변경과 무관한 기존 실패가 있으면 목록만 보고)
- [ ] 위 테스트 7개 존재·통과
- [ ] `api/app.py` 미변경
- [ ] 커밋 1개
