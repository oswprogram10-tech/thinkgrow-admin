'use strict';

// Capture synthetic operator-console screenshots in light and dark themes.
// Playwright is not a dependency of this repository, so this script drives the
// installed Microsoft Edge over the DevTools protocol (the same fallback the
// platform repository uses). A tiny local HTTP server serves web/dist and
// answers every API call with synthetic data; no production service or data is
// touched.
const { spawn } = require('node:child_process');
const { createServer } = require('node:http');
const { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join, resolve, basename, dirname, extname } = require('node:path');

const root = resolve(__dirname, '..');
const dist = join(root, 'web', 'dist');
// Usage: node tests/capture_admin_screens.js [screen ...] ; CAPTURE_DIR names the folder under docs/ui-screens.
// CAPTURE_3D=1 runs the browser with software WebGL (SwiftShader) so the 3D room shows; without it
// the browser runs without WebGL (--disable-gpu --disable-3d-apis) and the 2D screens are captured.
// With no screen names, only the newest screens (the last ones below) are taken.
// 'turn' takes three shots of the turn from home to the school applications wall (1280, light).
const out = join(root, 'docs', 'ui-screens', process.env.CAPTURE_DIR || 'ADM-ROOM-03');
const use3d = process.env.CAPTURE_3D === '1';
const allScreens = ['login', 'home', 'schools', 'invites', 'join-requests', 'school-applications',
  'game-reviews', 'audit', 'modal-school-admins',
  'menu-schools', 'confirm-revoke', 'confirm-assign', 'confirm-reject', 'turn'];
const screens = process.argv.length > 2 ? process.argv.slice(2) : ['home', 'join-requests', 'schools', 'confirm-revoke', 'turn'];
const widths = [1280, 390];
const edge = join(process.env['ProgramFiles(x86)'] || 'C:/Program Files (x86)',
  'Microsoft/Edge/Application/msedge.exe');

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

const schoolApplications = [
  { application_id: 'synthetic-application-1', school_name: '합성중앙초등학교', region: '부산광역시',
    institution_code: 'C200000002', applicant_name: '합성 신청자', applicant_email: 'applicant@example.invalid',
    status: 'pending', school_id: null, school_admin_id: null, public_reason: null, decided_at: null,
    revision: 1, created_at: '2026-11-23T08:40:00Z' },
];

const gameReviews = [
  { id: 'synthetic-game-1', title: '합성 구구단 놀이', version: '1.0.0', category: '수학 · 3학년',
    description: '합성 설명', status: 'pending_review', visibility: 'public',
    created_at: '2026-11-22T11:05:00Z', updated_at: null, reviewed_at: null, rejection_reason: null,
    revoked_at: null, revoke_reason: null, package_hash: null, package_bytes: 204800, unpacked_bytes: null,
    file_count: 6, entry_file: 'index.html', signature_status: null, local_compat: { compatible: true },
    marketplace_shared: false, marketplace_share_id: null, can_review: true },
  { id: 'synthetic-game-2', title: '합성 날씨 퀴즈', version: '0.9.1', category: '과학 · 4학년',
    description: '합성 설명', status: 'pending_review', visibility: 'private',
    created_at: '2026-11-23T14:20:00Z', updated_at: null, reviewed_at: null, rejection_reason: null,
    revoked_at: null, revoke_reason: null, package_hash: null, package_bytes: 512000, unpacked_bytes: null,
    file_count: 9, entry_file: 'index.html', signature_status: null, local_compat: null,
    marketplace_shared: false, marketplace_share_id: null, can_review: true },
];

const auditEvents = [
  { event_id: 'audit-1', timestamp: '2026-11-04T02:11:00Z', action: 'schools.create',
    target_type: 'school', target_id: school.school_id, admin_uid: 'synthetic-operator-uid',
    result: 'success', after_summary: { name: school.name } },
  { event_id: 'audit-2', timestamp: '2026-11-04T02:18:00Z', action: 'invites.issue',
    target_type: 'invite', target_id: 'synthetic-invite-3', admin_uid: 'synthetic-operator-uid',
    result: 'success', after_summary: { generation: 3 } },
];

const contentTypes = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
};

const sleep = ms => new Promise(done => setTimeout(done, ms));

function json(response, status, data) {
  const body = Buffer.from(JSON.stringify(data));
  response.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': body.length,
    'Cache-Control': 'no-store',
  });
  response.end(body);
}

function serveStatic(response, pathname) {
  const file = pathname === '/'
    ? join(dist, 'index.html')
    : join(dist, 'assets', basename(pathname));
  if (!existsSync(file)) {
    response.writeHead(404);
    response.end();
    return;
  }
  const body = readFileSync(file);
  response.writeHead(200, {
    'Content-Type': contentTypes[extname(file)] || 'application/octet-stream',
    'Content-Length': body.length,
    'Cache-Control': 'no-store',
  });
  response.end(body);
}

function createMockServer(state) {
  return createServer((request, response) => {
    const url = new URL(request.url || '/', 'http://127.0.0.1');
    const pathname = url.pathname;
    if (pathname === '/' || pathname.startsWith('/assets/')) {
      serveStatic(response, pathname);
      return;
    }
    if (pathname === '/favicon.ico') {
      response.writeHead(204);
      response.end();
      return;
    }
    if (pathname === '/api/health') {
      json(response, 200, { status: 'ok', app_env: 'test', firebase_project_id: 'demo-test', cookie_secure: false });
      return;
    }
    if (pathname === '/api/admin/session') {
      if (state.loginMode) {
        json(response, 401, { detail: 'not signed in' });
        return;
      }
      json(response, 200, {
        admin: {
          uid: 'synthetic-operator-uid', email: 'operator@example.invalid',
          permissions: ['schools.read', 'schools.write', 'games.review'],
        },
        csrf_token: 'synthetic-csrf',
      });
      return;
    }
    if (pathname === '/api/admin/schools') {
      json(response, 200, { schools: [school], total_count: 1, page_size: 20 });
      return;
    }
    if (pathname === `/api/admin/schools/${school.school_id}/invites`) {
      json(response, 200, { invites });
      return;
    }
    if (pathname === '/api/admin/join-requests') {
      json(response, 200, { requests: joinRequests, pending_count: 1 });
      return;
    }
    if (pathname === '/api/admin/school-applications') {
      json(response, 200, { status: url.searchParams.get('status') || 'pending', applications: schoolApplications });
      return;
    }
    if (pathname === '/api/admin/game-reviews') {
      json(response, 200, { status: url.searchParams.get('status') || 'pending_review', submissions: gameReviews });
      return;
    }
    if (pathname === '/api/admin/audit-events') {
      json(response, 200, { events: auditEvents });
      return;
    }
    if (pathname === `/api/admin/schools/${school.school_id}/school-admins`) {
      json(response, 200, {
        school_id: school.school_id, has_more: false, admins: [{
          admin_id: 'synthetic-admin', name: '합성 관리자',
          email: 'person@example.invalid', state: 'active',
        }],
      });
      return;
    }
    json(response, 404, { detail: 'not found' });
  });
}

async function main() {
  if (!existsSync(join(dist, 'index.html'))) {
    throw new Error(`Missing build: ${join(dist, 'index.html')} (run npm run build in web/ first)`);
  }
  if (!existsSync(edge)) throw new Error(`Microsoft Edge not found: ${edge}`);
  mkdirSync(out, { recursive: true });

  const state = { loginMode: false };
  const server = createMockServer(state);
  await new Promise((ready, fail) => {
    server.once('error', fail);
    server.listen(0, '127.0.0.1', ready);
  });
  const base = `http://127.0.0.1:${server.address().port}`;
  const profile = mkdtempSync(join(tmpdir(), 'thinkgrow-admin-capture-'));
  let browser;
  let socket;
  const pending = new Map();
  let sequence = 0;
  const captured = [];

  const send = (method, params = {}) => new Promise((done, fail) => {
    pending.set(++sequence, { done, fail });
    socket.send(JSON.stringify({ id: sequence, method, params }));
  });
  const evaluate = async expression => {
    const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (result.exceptionDetails) throw new Error(JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };
  const waitFor = async (expression, limit = 300) => {
    for (let attempt = 0; attempt < limit; attempt++) {
      if (await evaluate(expression)) return true;
      await sleep(100);
    }
    throw new Error('Timed out waiting for ' + expression + ' :: '
      + await evaluate('JSON.stringify({path: location.pathname, text: (document.getElementById("app")?.textContent || "").slice(0, 240)})'));
  };
  const clickTab = async name => {
    await evaluate(`(() => {
      const tab = document.querySelector('[data-tab=${JSON.stringify(name)}]');
      if (!tab) throw new Error('Missing tab: ' + ${JSON.stringify(name)});
      tab.click();
    })()`);
  };

  async function openScreen(name) {
    if (name === 'login') {
      await waitFor('!!document.getElementById("login-form")');
      return;
    }
    await waitFor('!!document.querySelector(".tab-nav")');
    if (name === 'home') {
      await waitFor('!!document.querySelector(".card-grid")');
      await waitFor('document.querySelectorAll(".tab-btn .count").length >= 3');
    } else if (name === 'schools') {
      await clickTab('schools');
      await waitFor('!!document.getElementById("school-search-input")');
    } else if (name === 'invites') {
      await clickTab('invites');
      await waitFor('!!document.getElementById("invite-school-select")');
    } else if (name === 'join-requests') {
      await clickTab('join_requests');
      await waitFor('!!document.getElementById("req-status-select")');
    } else if (name === 'school-applications') {
      await clickTab('school_applications');
      await waitFor('!!document.getElementById("school-app-status")');
    } else if (name === 'game-reviews') {
      await clickTab('game_reviews');
      await waitFor('!!document.getElementById("game-review-status")');
    } else if (name === 'audit') {
      await clickTab('audit');
      await waitFor('!!document.getElementById("audit-action-select")');
    } else if (name === 'modal-school-admins') {
      await clickTab('schools');
      await waitFor('!!document.getElementById("school-search-input")');
      await evaluate(`(() => {
        const button = [...document.querySelectorAll('button')]
          .find(node => node.textContent.trim() === '학교 관리자');
        if (!button) throw new Error('Missing school admin button');
        button.click();
      })()`);
      await waitFor('!!document.querySelector(".modal-dialog")');
    } else if (name === 'menu-schools') {
      await clickTab('schools');
      await waitFor('!!document.querySelector("[data-menu]")');
      await evaluate(`document.querySelector('[data-menu]').click()`);
      await waitFor('!document.querySelector(".menu").hidden');
    } else if (name === 'confirm-revoke') {
      await clickTab('invites');
      await waitFor('!!document.querySelector(".btn-revoke-invite")');
      await evaluate(`document.querySelector('.btn-revoke-invite').click()`);
      await waitFor('!!document.querySelector("#app-confirm[open]")');
    } else if (name === 'confirm-assign') {
      await clickTab('schools');
      await waitFor('!!document.getElementById("school-search-input")');
      await evaluate(`document.querySelector('.btn-school-admins').click()`);
      await waitFor('!!document.getElementById("form-assign-school-admin")');
      await evaluate(`(() => {
        document.getElementById('school-admin-name').value = '합성 관리자';
        document.getElementById('school-admin-email').value = 'new-admin@example.invalid';
        document.querySelector('#form-assign-school-admin button[type="submit"]').click();
      })()`);
      await waitFor('!!document.querySelector("#app-confirm[open]")');
    } else if (name === 'confirm-reject') {
      await clickTab('school_applications');
      await waitFor('!!document.querySelector(".btn-school-app-reject")');
      await evaluate(`document.querySelector('.btn-school-app-reject').click()`);
      await waitFor('!!document.querySelector("#app-confirm[open]")');
      await evaluate(`document.getElementById('confirm-input').value = '서류가 부족합니다'`);
    } else if (name === 'turn') {
      await waitFor('!!document.querySelector(".card-grid")');
    } else {
      throw new Error('Unknown screen: ' + name);
    }
    if (use3d && name !== 'login') {
      // Wait until the camera has stopped in front of the wall and the paper has faded in.
      await waitFor('document.body.classList.contains("room-3d") && !!document.body.dataset.roomArrived');
      await sleep(700);
    } else {
      await sleep(400);
    }
  }

  try {
    const gpuArgs = use3d
      ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
      : ['--disable-gpu', '--disable-3d-apis'];
    browser = spawn(edge, ['--headless', '--disable-extensions', ...gpuArgs, '--no-first-run',
      '--remote-debugging-port=0', '--user-data-dir=' + profile, 'about:blank'],
    { windowsHide: true, stdio: 'ignore' });
    for (let attempt = 0; !existsSync(join(profile, 'DevToolsActivePort')); attempt++) {
      if (attempt > 120) throw new Error('Browser did not start');
      await sleep(100);
    }
    const debugPort = readFileSync(join(profile, 'DevToolsActivePort'), 'utf8').split('\n')[0];
    const tabs = await (await fetch(`http://127.0.0.1:${debugPort}/json`)).json();
    const tab = tabs.find(item => item.type === 'page' && item.url === 'about:blank');
    socket = new WebSocket(tab.webSocketDebuggerUrl);
    await new Promise(ready => socket.addEventListener('open', ready, { once: true }));
    socket.addEventListener('message', event => {
      const message = JSON.parse(event.data);
      if (!message.id) return;
      const call = pending.get(message.id);
      pending.delete(message.id);
      message.error ? call.fail(message.error) : call.done(message.result);
    });
    await send('Page.enable');
    await send('Runtime.enable');
    await send('Network.enable');
    // The operator console loads the Firebase SDK; keep every external call
    // blocked so the run never reaches a live project.
    await send('Network.setBlockedURLs', { urls: ['https://*', 'wss://*'] });

    for (const name of screens) {
      state.loginMode = name === 'login';
      if (name === 'turn' && !use3d) throw new Error('turn needs CAPTURE_3D=1');
      for (const width of name === 'turn' ? [1280] : widths) {
        const height = width === 390 ? 844 : 900;
        await send('Emulation.setDeviceMetricsOverride', {
          width, height, deviceScaleFactor: 1, mobile: width < 700,
        });
        for (const theme of name === 'turn' ? ['light'] : ['light', 'dark']) {
          await send('Page.navigate', { url: `${base}/` });
          await waitFor('document.readyState === "complete"');
          await evaluate(`localStorage.setItem('thinkgrow-theme', ${JSON.stringify(theme)})`);
          await send('Page.reload', { ignoreCache: true });
          await waitFor('document.readyState === "complete"');
          await openScreen(name);
          const is3d = await evaluate('document.body.classList.contains("room-3d")');
          const snap = async label => {
            const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: !is3d && name !== 'menu-schools' });
            const file = join(out, `${label}-${theme}-${width}.png`);
            writeFileSync(file, Buffer.from(shot.data, 'base64'));
            captured.push(file);
            console.log(file);
          };
          if (name === 'turn') {
            // Home to the school applications wall: two steps (about one second). A screenshot takes
            // longer than that, so the page clock is frozen and moved by hand: the shots land at
            // the start, the middle and the end of the turn.
            await evaluate(`(() => {
              const realRaf = window.requestAnimationFrame.bind(window);
              window.__clock = performance.now();
              performance.now = () => window.__clock;
              window.requestAnimationFrame = cb => realRaf(() => cb(window.__clock));
            })()`);
            await clickTab('school_applications');
            await evaluate('window.__clock += 120');
            await sleep(300);
            await snap('turn-start');
            await evaluate('window.__clock += 400');
            await sleep(300);
            await snap('turn-mid');
            await evaluate('window.__clock += 3000');
            await waitFor('document.body.dataset.roomArrived === "school_applications"');
            await sleep(700);
            await snap('turn-end');
          } else {
            await snap(name);
          }
        }
      }
    }
  } finally {
    if (socket?.readyState === 1) {
      await send('Browser.close').catch(() => {});
      await sleep(300);
    }
    if (browser && browser.exitCode === null) browser.kill();
    await new Promise(done => server.close(done));
    if (resolve(dirname(profile)) === resolve(tmpdir()) && basename(profile).startsWith('thinkgrow-admin-capture-')) {
      for (let attempt = 0; attempt < 10; attempt++) {
        try { rmSync(profile, { recursive: true, force: true }); break; } catch { await sleep(200); }
      }
    }
  }
  console.log(`Captured ${captured.length} screenshots in ${out}`);
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
