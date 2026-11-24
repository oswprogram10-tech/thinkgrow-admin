'use strict';

// Browser checks for the 3D room, using only synthetic responses.
// The browser runs with software WebGL (SwiftShader) so a context exists without a GPU.
// The 2D path is covered by test_school_admin_ui.js, which runs with --disable-gpu --disable-3d-apis (no WebGL at all).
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
const invite = { invite_id: 'synthetic-invite', school_id: school.school_id, generation: 1, status: 'active',
  max_uses: 10, successful_uses: 1, reserved_uses: 0, revision: 1, expires_at: '2026-12-31T00:00:00Z', memo: '합성' };

const contentTypes = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
};
const sleep = ms => new Promise(done => setTimeout(done, ms));

function sendJson(response, data) {
  const body = Buffer.from(JSON.stringify(data));
  response.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Content-Length': body.length, 'Cache-Control': 'no-store' });
  response.end(body);
}

function serveStatic(response, pathname) {
  const file = pathname === '/' ? join(dist, 'index.html') : join(dist, 'assets', basename(pathname));
  if (!existsSync(file)) { response.writeHead(404); response.end(); return; }
  const body = readFileSync(file);
  response.writeHead(200, { 'Content-Type': contentTypes[extname(file)] || 'application/octet-stream', 'Content-Length': body.length, 'Cache-Control': 'no-store' });
  response.end(body);
}

async function main() {
  if (!existsSync(join(dist, 'index.html'))) throw new Error('Missing build (run npm run build in web/ first)');
  if (!existsSync(edge)) throw new Error(`Microsoft Edge not found: ${edge}`);

  const server = createServer((request, response) => {
    const pathname = new URL(request.url || '/', 'http://127.0.0.1').pathname;
    if (pathname === '/' || pathname.startsWith('/assets/')) return serveStatic(response, pathname);
    if (pathname === '/favicon.ico') { response.writeHead(204); response.end(); return; }
    if (pathname === '/api/health') return sendJson(response, { status: 'ok', app_env: 'test', firebase_project_id: 'demo-test', cookie_secure: false });
    if (pathname === '/api/admin/session') {
      return sendJson(response, {
        admin: { uid: 'synthetic', email: 'operator@example.invalid', permissions: ['schools.read', 'schools.write', 'games.review'] },
        csrf_token: 'synthetic-csrf',
      });
    }
    if (pathname === '/api/admin/schools') return sendJson(response, { schools: [school], total_count: 1, page_size: 20 });
    if (pathname === `/api/admin/schools/${school.school_id}/invites`) return sendJson(response, { invites: [invite] });
    if (pathname === '/api/admin/join-requests') return sendJson(response, { requests: [], pending_count: 0 });
    if (pathname === '/api/admin/school-applications') return sendJson(response, { status: 'pending', applications: [] });
    if (pathname === '/api/admin/game-reviews') return sendJson(response, { status: 'pending_review', submissions: [] });
    if (pathname === '/api/admin/audit-events') return sendJson(response, { events: [] });
    response.writeHead(404, { 'Content-Type': 'application/json' });
    response.end('{"detail":"not found"}');
  });
  await new Promise((ready, fail) => { server.once('error', fail); server.listen(0, '127.0.0.1', ready); });
  const base = `http://127.0.0.1:${server.address().port}`;
  const profile = mkdtempSync(join(tmpdir(), 'thinkgrow-admin-room3d-test-'));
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
  const waitFor = async (expression, limit = 200) => {
    for (let attempt = 0; attempt < limit; attempt++) {
      if (await evaluate(expression)) return true;
      await sleep(100);
    }
    throw new Error('Timed out waiting for ' + expression + ' :: '
      + await evaluate('JSON.stringify({arrived: document.body.dataset.roomArrived, cls: document.body.className})'));
  };
  const key = async name => {
    const code = name === 'ArrowLeft' ? 37 : 39;
    await send('Input.dispatchKeyEvent', { type: 'keyDown', key: name, code: name, windowsVirtualKeyCode: code });
    await send('Input.dispatchKeyEvent', { type: 'keyUp', key: name, code: name, windowsVirtualKeyCode: code });
  };
  const arrived = () => evaluate('document.body.dataset.roomArrived || ""');
  const clickTab = name => evaluate(`document.querySelector('[data-tab="${name}"]').click()`);

  try {
    browser = spawn(edge, ['--headless', '--disable-extensions', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
      '--ignore-gpu-blocklist', '--no-first-run', '--remote-debugging-port=0', '--user-data-dir=' + profile, 'about:blank'],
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
        errors.push(message.params.exceptionDetails?.exception?.description || message.params.exceptionDetails?.text || 'script error');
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
    await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });

    await send('Page.navigate', { url: `${base}/` });
    await waitFor('document.readyState === "complete"');

    // 1. Signed in: the 3D room is on and the camera stands at the home wall.
    await waitFor('document.body.classList.contains("room-3d") && document.body.dataset.roomArrived === "home"');
    assert.equal(await evaluate('document.getElementById("room-stage").hidden'), false);
    assert.equal(await evaluate('document.querySelectorAll(".tab-btn").length'), 7);

    // 2. Strip: join requests. The HTML paper sits exactly where the 3D paper is.
    await clickTab('join_requests');
    await waitFor('document.body.dataset.roomArrived === "join_requests"');
    // The paper fades in over 0.28 s; software WebGL draws slowly, so wait for the end of the fade.
    await waitFor('getComputedStyle(document.getElementById("tab-content")).opacity === "1"', 100);
    const sheet = await evaluate(`(() => {
      const cs = getComputedStyle(document.documentElement);
      const num = name => parseFloat(cs.getPropertyValue(name));
      const r = document.getElementById('tab-content').getBoundingClientRect();
      return {
        vars: { left: num('--sheet-left'), top: num('--sheet-top'), width: num('--sheet-width'), height: num('--sheet-height') },
        rect: { left: r.left, top: r.top, width: r.width, height: r.height },
        opacity: getComputedStyle(document.getElementById('tab-content')).opacity,
        win: { w: innerWidth, h: innerHeight },
      };
    })()`);
    for (const name of ['left', 'top', 'width', 'height']) {
      assert(Math.abs(sheet.vars[name] - sheet.rect[name]) <= 1, `paper ${name}: var ${sheet.vars[name]} vs element ${sheet.rect[name]}`);
    }
    assert(sheet.rect.left >= 0 && sheet.rect.top >= 0, 'paper starts inside the window');
    assert(sheet.rect.left + sheet.rect.width <= sheet.win.w && sheet.rect.top + sheet.rect.height <= sheet.win.h, 'paper ends inside the window');
    assert.equal(sheet.opacity, '1');

    // 3. Arrow keys turn to the next / previous wall.
    await evaluate('document.activeElement && document.activeElement.blur()');
    await key('ArrowRight');
    await waitFor('document.body.dataset.roomArrived === "school_applications"');
    await key('ArrowLeft');
    await waitFor('document.body.dataset.roomArrived === "join_requests"');
    assert.equal(await evaluate('document.querySelector(".tab-btn.active").dataset.tab'), 'join_requests');

    // 4. The side buttons do the same.
    await evaluate('document.querySelector(".room-step.next").click()');
    await waitFor('document.body.dataset.roomArrived === "school_applications"');
    await evaluate('document.querySelector(".room-step.prev").click()');
    await waitFor('document.body.dataset.roomArrived === "join_requests"');

    // 5. While the confirmation is open, the arrow keys do nothing.
    await clickTab('invites');
    await waitFor('document.body.dataset.roomArrived === "invites"');
    await waitFor('!!document.querySelector(".btn-revoke-invite")');
    await evaluate('document.querySelector(".btn-revoke-invite").click()');
    await waitFor('!!document.querySelector("#app-confirm[open]")');
    await key('ArrowLeft');
    await key('ArrowRight');
    await sleep(900);
    assert.equal(await arrived(), 'invites', 'arrow keys are ignored while the confirmation is open');
    await evaluate('document.getElementById("confirm-cancel").click()');
    await waitFor('!document.querySelector("#app-confirm[open]")');

    // 6. Reduced motion: no turning, the paper is there at once.
    await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
    const instant = await evaluate(`(() => {
      document.querySelector('[data-tab="audit"]').click();
      return document.body.dataset.roomArrived || '';
    })()`);
    assert.equal(instant, 'audit', 'with reduced motion the wall is reached in the same frame');
    await evaluate(`(() => { document.querySelector('[data-tab="home"]').click(); })()`);
    await waitFor('document.body.dataset.roomArrived === "home"');
    await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] });

    // 7. Logging out turns the 3D room off again.
    await evaluate('document.getElementById("logout-btn").click()');
    await waitFor('!document.body.classList.contains("room-3d") && document.getElementById("room-stage").hidden');
    assert.equal(await arrived(), '');
    assert.equal(await evaluate('document.querySelectorAll(".room-step").length'), 0);

    assert.equal(nativeDialogs, 0, 'native browser dialogs must never open');
    assert.deepEqual(errors, []);
    console.log('3D room browser flow passed.');
  } finally {
    if (socket?.readyState === 1) {
      await send('Browser.close').catch(() => {});
      await sleep(300);
    }
    if (browser && browser.exitCode === null) browser.kill();
    await new Promise(done => server.close(done));
    if (resolve(dirname(profile)) === resolve(tmpdir()) && basename(profile).startsWith('thinkgrow-admin-room3d-test-')) {
      for (let attempt = 0; attempt < 10; attempt++) {
        try { rmSync(profile, { recursive: true, force: true }); break; } catch { await sleep(200); }
      }
    }
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
