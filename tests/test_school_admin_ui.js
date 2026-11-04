'use strict';

// Exercises the built operator UI using only intercepted synthetic responses.
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

async function main() {
  const browser = await chromium.launch({headless: true,
    executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  const page = await browser.newPage();
  const calls = [], errors = [];
  let assigned = false, disabled = false;
  const school = {school_id: 'synthetic-school', name: '합성 학교', region: '합성 지역',
    status: 'active', revision: 1, created_at: '2026-01-01', updated_at: '2026-01-01'};
  const dist = path.join(__dirname, '..', 'web', 'dist');
  page.on('dialog', dialog => dialog.accept());
  page.on('pageerror', error => errors.push(error.message));
  await page.route('**/*', async route => {
    const req = route.request(), url = new URL(req.url());
    if (url.hostname !== 'synthetic.invalid') return route.abort();
    const p = url.pathname;
    if (p === '/' || p.startsWith('/assets/')) {
      const target = p === '/' ? path.join(dist, 'index.html') : path.join(dist, 'assets', path.basename(p));
      const type = p.endsWith('.js') ? 'application/javascript' : p.endsWith('.css') ? 'text/css' : 'text/html';
      return route.fulfill({status: 200, contentType: type, body: fs.readFileSync(target)});
    }
    let data;
    if (p === '/api/health') data = {status: 'ok', app_env: 'test', firebase_project_id: 'demo-test', cookie_secure: false};
    else if (p === '/api/admin/session') data = {admin: {uid: 'synthetic', email: 'operator@example.invalid', permissions: ['schools.read','schools.write']}, csrf_token: 'synthetic-csrf'};
    else if (p === '/api/admin/schools') data = {schools: [school], total_count: 1, page_size: 20};
    else if (p === '/api/admin/schools/synthetic-school/invites') data = {invites: []};
    else if (p === '/api/admin/join-requests') data = {requests: [], pending_count: 0};
    else if (p === '/api/admin/schools/synthetic-school/school-admins' && req.method() === 'GET') {
      data = {school_id: school.school_id, has_more: false, admins: assigned ? [{admin_id: 'synthetic-admin', name: '합성 관리자', email: 'person@example.invalid', state: disabled ? 'disabled' : 'active'}] : []};
    } else if (p === '/api/admin/schools/synthetic-school/school-admins' && req.method() === 'POST') {
      calls.push({path: p, body: req.postDataJSON(), csrf: req.headers()['x-csrf-token']});
      assigned = true;
      data = {school_id: school.school_id, admin_id: 'synthetic-admin', state: 'active', setup_url: 'https://example.invalid/setup-secret', setup_link_status: 'ready'};
    } else if (p === '/api/admin/schools/synthetic-school/school-admins/synthetic-admin/deactivate') {
      calls.push({path: p, csrf: req.headers()['x-csrf-token']});
      disabled = true; data = {school_id: school.school_id, admin_id: 'synthetic-admin', state: 'disabled'};
    } else return route.abort();
    return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(data)});
  });
  try {
    await page.goto('https://synthetic.invalid/');
    await page.getByRole('button', {name: '학교 관리', exact: true}).click();
    await page.getByRole('button', {name: '학교 관리자', exact: true}).click();
    await page.getByText('지정된 관리자가 없습니다.').waitFor();
    await page.locator('#school-admin-name').fill('합성 관리자');
    await page.locator('#school-admin-email').fill('person@example.invalid');
    await page.getByRole('button', {name: '관리자 지정'}).click();
    await page.locator('#school-admin-setup-url').waitFor();
    assert.equal(await page.locator('#school-admin-setup-url').inputValue(), 'https://example.invalid/setup-secret');
    await page.getByRole('button', {name: '권한 해제'}).click();
    await page.getByText('합성 관리자 · person@example.invalid · 해제됨', {exact: false}).waitFor();
    assert.equal(calls.length, 2);
    assert(calls.every(call => call.csrf === 'synthetic-csrf'));
    assert.deepEqual(calls[0].body, {name: '합성 관리자', email: 'person@example.invalid'});
    assert.equal(await page.locator('#school-admin-setup-url').count(), 0);
    assert.deepEqual(errors, []);
    console.log('Synthetic operator browser flow passed.');
  } finally { await browser.close(); }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
