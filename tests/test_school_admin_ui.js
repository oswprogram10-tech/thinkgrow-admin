'use strict';

// Exercises the built operator UI using only synthetic responses.
// Playwright is not a dependency of this repository, so the flow is driven
// through the installed Microsoft Edge over the DevTools protocol. A local
// server serves web/dist and answers the API calls with made-up data.
const { spawn } = require('node:child_process');
const assert = require('node:assert/strict');
const { createServer } = require('node:http');
const { existsSync, mkdtempSync, readFileSync, rmSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join, resolve, basename, dirname, extname } = require('node:path');

const root = resolve(__dirname, '..');
const dist = join(root, 'web', 'dist');
const edge = join(process.env['ProgramFiles(x86)'] || 'C:/Program Files (x86)',
  'Microsoft/Edge/Application/msedge.exe');

const school = { school_id: 'synthetic-school', name: '합성 학교', region: '합성 지역',
  status: 'active', revision: 1, created_at: '2026-01-01', updated_at: '2026-01-01' };

const contentTypes = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
};

const sleep = ms => new Promise(done => setTimeout(done, ms));

function sendJson(response, status, data) {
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

function readBody(request) {
  return new Promise(done => {
    const chunks = [];
    request.on('data', chunk => chunks.push(chunk));
    request.on('end', () => done(Buffer.concat(chunks).toString('utf8')));
  });
}

async function main() {
  if (!existsSync(join(dist, 'index.html'))) {
    throw new Error(`Missing build: ${join(dist, 'index.html')} (run npm run build in web/ first)`);
  }
  if (!existsSync(edge)) throw new Error(`Microsoft Edge not found: ${edge}`);

  const calls = [];
  // List requests answer after a short delay so overlap between them is visible.
  const listPaths = new Set(['/api/admin/schools', '/api/admin/schools/synthetic-school/invites', '/api/admin/join-requests']);
  let listInFlight = 0;
  let listMaxInFlight = 0;
  let assigned = false;
  let disabled = false;

  const server = createServer(async (request, response) => {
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
      sendJson(response, 200, { status: 'ok', app_env: 'test', firebase_project_id: 'demo-test', cookie_secure: false });
      return;
    }
    if (pathname === '/api/admin/session') {
      sendJson(response, 200, {
        admin: { uid: 'synthetic', email: 'operator@example.invalid', permissions: ['schools.read', 'schools.write'] },
        csrf_token: 'synthetic-csrf',
      });
      return;
    }
    if (listPaths.has(pathname)) {
      listInFlight += 1;
      listMaxInFlight = Math.max(listMaxInFlight, listInFlight);
      await sleep(150);
      listInFlight -= 1;
    }
    if (pathname === '/api/admin/schools') {
      sendJson(response, 200, { schools: [school], total_count: 1, page_size: 20 });
      return;
    }
    if (pathname === '/api/admin/schools/synthetic-school/invites') {
      sendJson(response, 200, { invites: [] });
      return;
    }
    if (pathname === '/api/admin/join-requests') {
      sendJson(response, 200, { requests: [], pending_count: 0 });
      return;
    }
    if (pathname === '/api/admin/schools/synthetic-school/school-admins' && request.method === 'GET') {
      sendJson(response, 200, {
        school_id: school.school_id,
        has_more: false,
        admins: assigned ? [{ admin_id: 'synthetic-admin', name: '합성 관리자',
          email: 'person@example.invalid', state: disabled ? 'disabled' : 'active' }] : [],
      });
      return;
    }
    if (pathname === '/api/admin/schools/synthetic-school/school-admins' && request.method === 'POST') {
      const body = JSON.parse(await readBody(request) || '{}');
      calls.push({ path: pathname, body, csrf: request.headers['x-csrf-token'] });
      assigned = true;
      sendJson(response, 200, {
        school_id: school.school_id, admin_id: 'synthetic-admin', state: 'active',
        setup_url: 'https://example.invalid/setup-secret', setup_link_status: 'ready',
      });
      return;
    }
    if (pathname === '/api/admin/schools/synthetic-school/school-admins/synthetic-admin/deactivate') {
      await readBody(request);
      calls.push({ path: pathname, csrf: request.headers['x-csrf-token'] });
      disabled = true;
      sendJson(response, 200, { school_id: school.school_id, admin_id: 'synthetic-admin', state: 'disabled' });
      return;
    }
    sendJson(response, 404, { detail: 'not found' });
  });
  await new Promise((ready, fail) => {
    server.once('error', fail);
    server.listen(0, '127.0.0.1', ready);
  });
  const base = `http://127.0.0.1:${server.address().port}`;
  const profile = mkdtempSync(join(tmpdir(), 'thinkgrow-admin-ui-test-'));
  let browser;
  let socket;
  const pending = new Map();
  const errors = [];
  let nativeDialogs = 0;
  let sequence = 0;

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
      + await evaluate('JSON.stringify({text: (document.body?.textContent || "").slice(0, 400)})'));
  };

  try {
    browser = spawn(edge, ['--headless', '--disable-extensions', '--disable-gpu', '--disable-3d-apis', '--no-first-run',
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
      if (message.method === 'Page.javascriptDialogOpening') {
        nativeDialogs += 1;
        send('Page.handleJavaScriptDialog', { accept: true }).catch(() => {});
        return;
      }
      if (message.method === 'Runtime.exceptionThrown') {
        errors.push(message.params.exceptionDetails?.exception?.description
          || message.params.exceptionDetails?.text || 'script error');
        return;
      }
      if (!message.id) return;
      const call = pending.get(message.id);
      pending.delete(message.id);
      message.error ? call.fail(message.error) : call.done(message.result);
    });
    await send('Page.enable');
    await send('Runtime.enable');
    await send('Network.enable');
    await send('Network.setBlockedURLs', { urls: ['https://*', 'wss://*'] });
    await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 1000, deviceScaleFactor: 1, mobile: false });

    await send('Page.navigate', { url: `${base}/` });
    await waitFor('document.readyState === "complete"');
    await waitFor('!!document.querySelector(".tab-nav")');

    assert(listMaxInFlight >= 2, `list requests should load in parallel (max in flight ${listMaxInFlight})`);

    // The tab switch draws the view right away instead of after the refresh.
    const switchedAtOnce = await evaluate(`(() => {
      document.querySelector('[data-tab="schools"]').click();
      return !!document.getElementById('school-search-input');
    })()`);
    assert.equal(switchedAtOnce, true, 'schools tab renders synchronously on click');
    await waitFor('!document.body.classList.contains("is-busy")');

    // Row actions: one visible button, the rest in the "more" menu.
    const row = await evaluate(`(() => {
      const visible = [...document.querySelectorAll('.data-table tbody tr .actions > button')]
        .map(node => node.textContent.trim() || node.getAttribute('aria-label'));
      const menu = document.querySelector('.data-table tbody tr .menu');
      return { visible, hidden: menu.hidden, items: [...menu.querySelectorAll('[role=menuitem]')].map(n => n.textContent.trim()) };
    })()`);
    assert.deepEqual(row.visible, ['초대 코드', '합성 학교 더보기']);
    assert.equal(row.hidden, true);
    assert.deepEqual(row.items, ['정보 수정', '소속 교사', '학교 관리자']);
    // Keyboard: open with ArrowDown on the button, move with arrows, Esc returns focus.
    // A background refresh may redraw the row just before the key arrives, so retry the whole step.
    for (let attempt = 0; ; attempt++) {
      await evaluate(`document.querySelector('[data-menu]').focus()`);
      await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40 });
      await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40 });
      await sleep(300);
      if (await evaluate('!document.querySelector(".menu").hidden && document.activeElement.textContent.trim() === "정보 수정"')) break;
      assert(attempt < 5, 'ArrowDown on the more button should open the menu');
    }
    assert.equal(await evaluate(`document.querySelector('[data-menu]').getAttribute('aria-expanded')`), 'true');
    await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40 });
    await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'ArrowDown', code: 'ArrowDown', windowsVirtualKeyCode: 40 });
    await waitFor('document.activeElement.textContent.trim() === "소속 교사"');
    await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
    await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
    await waitFor('document.querySelector(".menu").hidden && document.activeElement === document.querySelector("[data-menu]")');

    await evaluate(`(() => {
      const button = [...document.querySelectorAll('button')]
        .find(node => node.textContent.trim() === '학교 관리자');
      if (!button) throw new Error('Missing school admin button');
      button.click();
    })()`);
    await waitFor('!!document.querySelector(".modal-dialog")');
    await waitFor('document.body.textContent.includes("지정된 관리자가 없습니다.")');

    await evaluate(`(() => {
      document.getElementById('school-admin-name').value = '합성 관리자';
      document.getElementById('school-admin-email').value = 'person@example.invalid';
      document.querySelector('#form-assign-school-admin button[type="submit"]').click();
    })()`);
    // The in-page confirmation (not a native dialog) asks first; cancel keeps the form.
    await waitFor('!!document.querySelector("#app-confirm[open]")');
    // Esc on the confirmation closes only the confirmation, not the modal under it.
    await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
    await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
    await waitFor('!document.querySelector("#app-confirm[open]")');
    assert.equal(await evaluate('!!document.querySelector(".modal-dialog")'), true, 'modal stays open after Esc on confirm');
    assert.equal(calls.length, 0, 'Esc must not call the API');
    await evaluate(`document.querySelector('#form-assign-school-admin button[type="submit"]').click()`);
    await waitFor('!!document.querySelector("#app-confirm[open]")');
    assert.equal(await evaluate(`document.getElementById('app-confirm').parentElement === document.body`), true);
    assert.equal(await evaluate(`document.getElementById('confirm-ok').className`), 'btn btn-primary');
    await evaluate(`document.getElementById('confirm-cancel').click()`);
    await waitFor('!document.querySelector("#app-confirm[open]")');
    assert.equal(calls.length, 0, 'cancel must not call the API');
    assert.equal(await evaluate('!!document.getElementById("school-admin-setup-url")'), false);
    await evaluate(`document.querySelector('#form-assign-school-admin button[type="submit"]').click()`);
    await waitFor('!!document.querySelector("#app-confirm[open]")');
    await evaluate(`document.getElementById('confirm-ok').click()`);
    await waitFor('!!document.getElementById("school-admin-setup-url")');
    const setupUrl = await evaluate('document.getElementById("school-admin-setup-url").value');
    assert.equal(setupUrl, 'https://example.invalid/setup-secret');

    await evaluate(`document.querySelector('.btn-deactivate-school-admin').click()`);
    await waitFor('!!document.querySelector("#app-confirm[open]")');
    assert.equal(await evaluate(`document.getElementById('confirm-ok').className`), 'btn btn-danger');
    assert.equal(await evaluate(`document.activeElement.id`), 'confirm-cancel');
    await evaluate(`document.getElementById('confirm-ok').click()`);
    await waitFor('document.body.textContent.includes("합성 관리자 · person@example.invalid · 해제됨")');
    assert.equal(calls.length, 2);
    assert(calls.every(call => call.csrf === 'synthetic-csrf'));
    assert.deepEqual(calls[0].body, { name: '합성 관리자', email: 'person@example.invalid' });
    assert.equal(await evaluate('!!document.getElementById("school-admin-setup-url")'), false);
    assert.equal(nativeDialogs, 0, 'native browser dialogs must never open');
    assert.deepEqual(errors, []);
    console.log('Synthetic operator browser flow passed.');
  } finally {
    if (socket?.readyState === 1) {
      await send('Browser.close').catch(() => {});
      await sleep(300);
    }
    if (browser && browser.exitCode === null) browser.kill();
    await new Promise(done => server.close(done));
    if (resolve(dirname(profile)) === resolve(tmpdir()) && basename(profile).startsWith('thinkgrow-admin-ui-test-')) {
      for (let attempt = 0; attempt < 10; attempt++) {
        try { rmSync(profile, { recursive: true, force: true }); break; } catch { await sleep(200); }
      }
    }
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
