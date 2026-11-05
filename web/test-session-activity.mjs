// Unit checks for the idle auto-logout and keep-warm controller.
// Runs the TypeScript source in Node with a fake clock, window and storage.
import assert from 'node:assert/strict';
import { readFileSync, mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import ts from 'typescript';

const source = readFileSync(new URL('./src/session-activity.ts', import.meta.url), 'utf8');
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 },
}).outputText;
const dir = mkdtempSync(join(tmpdir(), 'session-activity-'));
const file = join(dir, 'session-activity.mjs');
writeFileSync(file, js);

const listeners = new Map();
const intervals = new Map();
let nextInterval = 1;
const store = new Map();
globalThis.window = {
  addEventListener: (name, fn) => listeners.set(name, fn),
  removeEventListener: name => listeners.delete(name),
  setInterval: (fn, ms) => { const id = nextInterval++; intervals.set(id, { fn, ms }); return id; },
  clearInterval: id => intervals.delete(id),
  localStorage: {
    getItem: key => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
  },
};
globalThis.document = { visibilityState: 'visible', addEventListener() {}, removeEventListener() {} };

const mod = await import(pathToFileURL(file).href);
const { createSessionActivity, IDLE_LOGOUT_MS, KEEP_WARM_MS, SERVER_TOUCH_MS, ACTIVITY_STORAGE_KEY } = mod;

let clock = 1_000_000;
const calls = { idle: 0, ping: 0, touch: 0 };
const controller = createSessionActivity({
  now: () => clock,
  onIdle: () => { calls.idle += 1; },
  pingServer: () => { calls.ping += 1; },
  touchServer: () => { calls.touch += 1; },
});

controller.start();
assert.ok(controller.running());
assert.equal(IDLE_LOGOUT_MS, 15 * 60 * 1000);
assert.ok([...intervals.values()].some(t => t.ms === KEEP_WARM_MS), 'keep-warm ping is scheduled');
assert.ok(KEEP_WARM_MS < 5 * 60 * 1000, 'pings come often enough to keep the server warm');
for (const name of ['pointerdown', 'keydown', 'wheel', 'touchstart']) assert.ok(listeners.has(name), name);

// Keep-warm pings do not count as activity.
[...intervals.values()].find(t => t.ms === KEEP_WARM_MS).fn();
assert.equal(calls.ping, 1);

// 14 minutes of no input: still logged in.
clock += 14 * 60 * 1000;
await controller.check();
assert.equal(calls.idle, 0);

// Input resets the clock; typing without server requests touches the session.
listeners.get('keydown')();
assert.equal(Number(store.get(ACTIVITY_STORAGE_KEY)), clock, 'activity is shared with other tabs');
await controller.check();
assert.equal(calls.touch, 1, 'server idle clock is refreshed while the operator works');
await controller.check();
assert.equal(calls.touch, 1, 'no second touch right away');

// Another tab's activity keeps this tab logged in.
clock += 10 * 60 * 1000;
store.set(ACTIVITY_STORAGE_KEY, String(clock));
clock += 10 * 60 * 1000;
await controller.check();
assert.equal(calls.idle, 0);
assert.equal(calls.touch, 2, 'recent input in another tab also refreshes the server clock');

// A real request counts as reaching the server, so no extra touch is needed.
controller.noteActivity();
controller.noteServerRequest();
clock += SERVER_TOUCH_MS - 1000;
await controller.check();
assert.equal(calls.touch, 2);

// 15 minutes with no input anywhere: log out once and stop all timers.
clock += IDLE_LOGOUT_MS;
await controller.check();
await controller.check();
assert.equal(calls.idle, 1);
assert.equal(controller.running(), false);
assert.equal(intervals.size, 0, 'keep-warm stops after logout');
assert.equal(listeners.has('keydown'), false);

rmSync(dir, { recursive: true, force: true });
console.log('session-activity: all checks passed');
