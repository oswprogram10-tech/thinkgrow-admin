// Unit checks for the plain-Korean error and status words (src/messages.ts).
import assert from 'node:assert/strict';
import { readFileSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import ts from 'typescript';

const dir = mkdtempSync(join(tmpdir(), 'messages-'));
const source = readFileSync(new URL('./src/messages.ts', import.meta.url), 'utf8');
const js = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 } }).outputText;
const file = join(dir, 'messages.mjs');
writeFileSync(file, js);
const { apiErrorText, loginErrorText, joinStatusLabel, shortDateTime, shortDate, shortTime } = await import(pathToFileURL(file).href);

const hangul = /[가-힣]/;

// Korean server messages are kept as they are.
assert.equal(apiErrorText(409, 'INVITE_LIMIT', '정원이 가득 찼습니다.'), '정원이 가득 찼습니다.');
// English developer sentences become Korean.
assert.match(apiErrorText(409, 'CONFLICT', 'Revision conflict: current revision is 2, expected 1.'), /먼저 바뀌었습니다/);
assert.match(apiErrorText(404, 'NOT_FOUND', 'School not found'), /찾을 수 없습니다/);
assert.match(apiErrorText(403, 'ADMIN_FORBIDDEN', 'Forbidden'), /권한/);
assert.match(apiErrorText(503, undefined, undefined), /잠시 뒤/);
assert.match(apiErrorText(500, 'INTERNAL', ''), /잠시 뒤/);
for (const status of [400, 401, 403, 404, 409, 418, 422, 429, 500, 502, 503]) {
  assert.ok(hangul.test(apiErrorText(status, undefined, 'Some English text')), `status ${status}`);
}

// Firebase sign-in errors never show the raw "Firebase: Error (auth/...)" text.
const raw = (code) => ({ code, message: `Firebase: Error (${code}).` });
assert.equal(loginErrorText(raw('auth/wrong-password')), '이메일 또는 비밀번호가 맞지 않습니다.');
assert.equal(loginErrorText(raw('auth/invalid-credential')), '이메일 또는 비밀번호가 맞지 않습니다.');
assert.match(loginErrorText(raw('auth/too-many-requests')), /잠시 뒤/);
assert.match(loginErrorText(raw('auth/some-new-code')), /이메일과 비밀번호/);
assert.ok(!loginErrorText(raw('auth/some-new-code')).includes('Firebase'));
assert.match(loginErrorText({ code: 'ADMIN_NOT_ACTIVE', message: 'x' }), /관리자 명부/);
assert.equal(loginErrorText({ code: 'X', message: '한국어 서버 문장' }), '한국어 서버 문장');
assert.ok(hangul.test(loginErrorText({ message: 'Network down' })));
assert.ok(hangul.test(loginErrorText(null)));

// Join request states in Korean; unknown values never show the English code.
assert.deepEqual(joinStatusLabel('pending'), ['대기 중', 'badge-pending']);
assert.equal(joinStatusLabel('completed')[0], '가입 완료');
assert.equal(joinStatusLabel('something_new')[0], '알 수 없음');

// Dates: the same short form as the lists.
// Korea time (UTC+9), whatever the computer's own time zone is.
assert.equal(shortDateTime('2026-12-07T04:31:47.236890+00:00'), '2026-12-07 13:31');
assert.equal(shortDateTime('2026-12-07T15:10:00Z'), '2026-12-08 00:10', 'crosses midnight');
assert.equal(shortDateTime('2026-12-07T04:31:47'), '2026-12-07 13:31', 'no zone means UTC');
assert.equal(shortDateTime('2026-12-07T13:31:00+09:00'), '2026-12-07 13:31');
assert.equal(shortDateTime('엉터리'), '엉터리', 'unreadable text is shown as is');
assert.equal(shortDate('2027-01-06T20:00:00+00:00'), '2027-01-07');
assert.equal(shortDate(undefined), '-');
assert.equal(shortTime('2026-12-07T04:31:47Z'), '13:31');
assert.equal(shortDateTime(null), '-');

console.log('message wording tests passed');
