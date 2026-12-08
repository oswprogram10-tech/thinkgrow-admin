// 도메인 계획 D-5: 옛 관리자 주소 넘기기와 이메일 인증 링크 확인. 네트워크를 쓰지 않는다.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const html = readFileSync(new URL('./index.html', import.meta.url), 'utf8');
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(match => match[1]);
const redirect = scripts.find(code => code.includes('admin.thinkgrow.kr'));
assert.ok(redirect, 'index.html has the legacy-host redirect');
assert.ok(html.indexOf(redirect) < html.indexOf('src="/src/main.ts"'), 'redirect runs before the app loads');

function open(hostname, pathname = '/schools', search = '?page=2', hash = '#top') {
  const replaced = [];
  const location = { hostname, pathname, search, hash, replace: url => replaced.push(url) };
  vm.runInNewContext(redirect, { location });
  return replaced;
}

for (const host of ['thinkgrow-admin-schoolclassscorecheck.web.app', 'thinkgrow-admin-schoolclassscorecheck.firebaseapp.com']) {
  assert.deepEqual(open(host), ['https://admin.thinkgrow.kr/schools?page=2#top'], host);
}
for (const host of ['admin.thinkgrow.kr', 'localhost', '127.0.0.1', 'thinkgrow.kr', 'schoolclassscorecheck.web.app']) {
  assert.deepEqual(open(host), [], host + ' must not redirect');
}

const main = readFileSync(new URL('./src/main.ts', import.meta.url), 'utf8');
assert.ok(main.includes('href="https://thinkgrow.kr/email-verification.html"'), 'verification link uses the public address');
assert.ok(!main.includes('schoolclassscorecheck.web.app'), 'no old app address in the admin UI');
console.log('domain redirect checks passed');
