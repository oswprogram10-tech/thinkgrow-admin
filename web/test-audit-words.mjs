// Unit checks for the audit log wording (src/audit-words.ts).
import assert from 'node:assert/strict';
import { readFileSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import ts from 'typescript';

const dir = mkdtempSync(join(tmpdir(), 'audit-words-'));
const source = readFileSync(new URL('./src/audit-words.ts', import.meta.url), 'utf8');
const js = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 } }).outputText;
const file = join(dir, 'audit-words.mjs');
writeFileSync(file, js);
const { AUDIT_ACTION_GROUPS, auditActionLabel, auditResult, auditActor, auditTargetType, auditSummary } = await import(pathToFileURL(file).href);

// Every action the API records has a Korean name and appears once in the filter.
// (Kept in step with the record_audit_event calls under api/.)
const recorded = [
  'schools.create', 'schools.update',
  'school_applications.school_created', 'school_applications.approve', 'school_applications.reject',
  'school_admin.assign', 'school_admin.deactivate',
  'invites.issue', 'invites.rotate', 'invites.revoke',
  'teacher_application.submit', 'teacher_application.withdraw', 'teacher_application.complete',
  'join_requests.approve', 'join_requests.reject', 'join_requests.revoke_approval', 'join_requests.expire',
  'membership.link', 'membership.teacher_app_sync', 'memberships.suspend', 'memberships.reactivate',
  'game_submission.approve', 'game_submission.reject', 'game_submission.revoke',
];
const inFilter = AUDIT_ACTION_GROUPS.flatMap((g) => g.actions.map(([value]) => value));
assert.deepEqual([...inFilter].sort(), [...recorded].sort());
assert.equal(new Set(inFilter).size, inFilter.length);
for (const action of recorded) assert.match(auditActionLabel(action), /[가-힣]/);
assert.equal(auditActionLabel('something.new'), '기타 작업');

// Results in Korean.
assert.deepEqual(auditResult('success'), ['성공', 'badge-active']);
assert.equal(auditResult('failure')[0], '실패');
assert.equal(auditResult('failed')[0], '실패');
assert.equal(auditResult('started')[0], '시작');

// Who: email first, then plain names for automatic jobs and school administrators.
assert.equal(auditActor('uid123456789', 'op@example.invalid'), 'op@example.invalid');
assert.equal(auditActor('system:join-request-expiry', null), '자동 처리 (기한 만료)');
assert.equal(auditActor('system:other', null), '자동 처리');
assert.equal(auditActor('school_admin:sadm_1', null), '학교 관리자');
assert.equal(auditActor('abcdefghijkl', null), '운영자 (abcdefgh…)');
assert.equal(auditTargetType('join_request'), '가입 요청');

// What changed, in short sentences; no JSON, no revision numbers.
const names = (id) => (id === 'sch_1' ? '합성초등학교' : undefined);
let s = auditSummary({ status: 'pending', revision: 1 }, { status: 'approved', revision: 2 }, names);
assert.deepEqual(s.lines, ['상태: 대기 중 → 승인됨']);
assert.equal(s.hasMore, false);
s = auditSummary(
  { name: 'A', region: '서울', institution_code: null, status: 'active', revision: 1 },
  { name: 'B', region: '서울', institution_code: null, status: 'archived', revision: 2 }, names);
assert.deepEqual(s.lines, ['상태: 정상 → 보관됨', '이름: A → B']);
s = auditSummary(null, { school_id: 'sch_1', generation: 2, max_uses: 100, expires_at: '2027-01-06T00:00:00+00:00' }, names);
assert.deepEqual(s.lines, ['학교: 합성초등학교', '코드: 제2세대', '최대 가입 정원: 100명', '유효 기한: 2027-01-06']);
s = auditSummary(null, { school_id: 'sch_1', error_code: 'TEACHER_APP_SYNC_FAILED' }, names);
assert.deepEqual(s.lines, ['학교: 합성초등학교', '오류: 교사 앱에 반영하지 못함']);
s = auditSummary(null, { email_sha256: 'ab'.repeat(32), admin_id: 'sadm_1' }, names);
assert.deepEqual(s.lines, []);
assert.equal(s.hasMore, true, 'IDs stay reachable in the original record');
assert.ok(!JSON.stringify(auditSummary(null, { email_sha256: 'x' }).lines).includes('x'));
s = auditSummary({ old_invite_id: 'i1', generation: 1 }, { new_invite_id: 'i2', generation: 2 }, names);
assert.deepEqual(s.lines, ['코드: 제1세대 → 제2세대']);
assert.equal(s.hasMore, true);
s = auditSummary({ state: 'legacy_unassigned' }, { school_id: 'sch_x', school_name: '예시학교', state: 'active', revision: 3 }, names);
assert.deepEqual(s.lines, ['상태: 미배정 → 정상', '학교: 예시학교']);

console.log('audit wording tests passed');
