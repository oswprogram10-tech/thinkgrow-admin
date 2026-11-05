'use strict';

// Capture synthetic operator-console screenshots in light and dark themes.
// Playwright only; every response is intercepted and contains synthetic data.
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const dist = path.join(root, 'web', 'dist');
const out = path.join(root, 'docs', 'ui-screens', 'UI-ADM-01');
const base = 'https://synthetic.invalid';
const screens = ['login', 'home', 'schools', 'invites', 'join-requests', 'audit', 'modal-school-admins'];
const widths = [1280, 390];

const school = {
  school_id: 'synthetic-school', name: '합성초등학교', region: '서울특별시',
  institution_code: 'B100000001', status: 'active', revision: 3,
  created_at: '2026-03-02T09:00:00Z', updated_at: '2026-10-30T09:00:00Z',
};

const invites = [
  { invite_id: 'synthetic-invite-3', school_id: school.school_id, generation: 3, status: 'active',
    max_uses: 100, successful_uses: 42, reserved_uses: 3, revision: 2,
    expires_at: '2026-12-31T00:00:00Z', memo: '2026학년도 교사용' },
  { invite_id: 'synthetic-invite-2', school_id: school.school_id, generation: 2, status: 'revoked',
    max_uses: 80, successful_uses: 80, reserved_uses: 0, revision: 4,
    expires_at: '2026-08-31T00:00:00Z', memo: '정기 교체' },
];

const joinRequests = [
  { request_id: 'synthetic-request-1', name: '합성 교사', email: 'teacher@example.invalid',
    school_id: school.school_id, school_name: school.name, status: 'pending', invite_generation: 3,
    revision: 1, created_at: '2026-11-03T10:24:00Z', public_reason: '같은 학교 재직 중' },
  { request_id: 'synthetic-request-2', name: '합성 교사 둘', email: 'teacher2@example.invalid',
    school_id: school.school_id, school_name: school.name, status: 'approved', invite_generation: 3,
    revision: 2, created_at: '2026-11-02T15:10:00Z' },
];

const auditEvents = [
  { event_id: 'audit-1', timestamp: '2026-11-04T02:11:00Z', action: 'schools.create',
    target_type: 'school', target_id: school.school_id, admin_uid: 'synthetic-operator-uid',
    result: 'success', after_summary: { name: school.name } },
  { event_id: 'audit-2', timestamp: '2026-11-04T02:18:00Z', action: 'invites.issue',
    target_type: 'invite', target_id: 'synthetic-invite-3', admin_uid: 'synthetic-operator-uid',
    result: 'success', after_summary: { generation: 3 } },
];

function json(route, data, status = 200) {
  return route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(data) });
}

function serveStatic(route, pathname) {
  const target = pathname === '/' ? path.join(dist, 'index.html') : path.join(dist, 'assets', path.basename(pathname));
  if (!fs.existsSync(target)) return route.abort();
  const type = pathname.endsWith('.js') ? 'application/javascript'
    : pathname.endsWith('.css') ? 'text/css' : 'text/html';
  return route.fulfill({ status: 200, contentType: type, body: fs.readFileSync(target) });
}

async function preparePage(context, screen) {
  const page = await context.newPage();
  const login = screen === 'login';
  await page.route('**/*', async route => {
    const url = new URL(route.request().url());
    if (url.hostname !== 'synthetic.invalid') return route.abort();
    const p = url.pathname;
    if (p === '/' || p.startsWith('/assets/')) return serveStatic(route, p);
    if (p === '/api/health') {
      return json(route, { status: 'ok', app_env: 'test', firebase_project_id: 'demo-test', cookie_secure: false });
    }
    if (p === '/api/admin/session') {
      if (login) return json(route, { detail: 'not signed in' }, 401);
      return json(route, { admin: {
        uid: 'synthetic-operator-uid', email: 'operator@example.invalid',
        permissions: ['schools.read', 'schools.write'],
      }, csrf_token: 'synthetic-csrf' });
    }
    if (p === '/api/admin/schools') {
      return json(route, { schools: [school], total_count: 1, page_size: 20 });
    }
    if (p === `/api/admin/schools/${school.school_id}/invites`) {
      return json(route, { invites });
    }
    if (p === '/api/admin/join-requests') {
      return json(route, { requests: joinRequests, pending_count: 1 });
    }
    if (p === '/api/admin/audit-events') {
      return json(route, { events: auditEvents });
    }
    if (p === `/api/admin/schools/${school.school_id}/school-admins`) {
      return json(route, { school_id: school.school_id, has_more: false, admins: [{
        admin_id: 'synthetic-admin', name: '합성 관리자',
        email: 'person@example.invalid', state: 'active',
      }] });
    }
    return route.abort();
  });
  await page.goto(`${base}/`);
  return page;
}

async function openScreen(page, screen) {
  if (screen === 'login') {
    await page.locator('#login-form').waitFor();
    return;
  }
  await page.locator('.tab-nav').waitFor();
  if (screen === 'home') {
    await page.locator('.card-grid').waitFor();
  } else if (screen === 'schools') {
    await page.locator('[data-tab="schools"]').click();
    await page.locator('#school-search-input').waitFor();
  } else if (screen === 'invites') {
    await page.locator('[data-tab="invites"]').click();
    await page.locator('#invite-school-select').waitFor();
  } else if (screen === 'join-requests') {
    await page.locator('[data-tab="join_requests"]').click();
    await page.locator('#req-status-select').waitFor();
  } else if (screen === 'audit') {
    await page.locator('[data-tab="audit"]').click();
    await page.locator('#audit-action-select').waitFor();
  } else if (screen === 'modal-school-admins') {
    await page.locator('[data-tab="schools"]').click();
    await page.getByRole('button', { name: '학교 관리자', exact: true }).click();
    await page.locator('.modal-dialog').waitFor();
  }
  await page.waitForTimeout(150);
}

async function main() {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe',
  });
  try {
    for (const screen of screens) {
      for (const theme of ['light', 'dark']) {
        for (const width of widths) {
          const height = width === 390 ? 844 : 900;
          const context = await browser.newContext({
            viewport: { width, height }, locale: 'ko-KR', timezoneId: 'Asia/Seoul',
            isMobile: width === 390, hasTouch: width === 390,
          });
          await context.addInitScript(value => {
            try { localStorage.setItem('thinkgrow-theme', value); } catch (error) { /* keep light */ }
          }, theme);
          const page = await preparePage(context, screen);
          await openScreen(page, screen);
          const file = path.join(out, `${screen}-${theme}-${width}.png`);
          await page.screenshot({ path: file, fullPage: true });
          console.log(file);
          await context.close();
        }
      }
    }
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
