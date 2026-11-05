// Idle auto-logout and keep-warm timers for a logged-in operator.
//
// Idle time is measured from real input only (pointer, keys, wheel, touch),
// shared across tabs through localStorage. Background pings never count.

export const IDLE_LOGOUT_MS = 15 * 60 * 1000;
export const IDLE_CHECK_MS = 30 * 1000;
export const KEEP_WARM_MS = 4 * 60 * 1000;
export const SERVER_TOUCH_MS = 5 * 60 * 1000;
export const ACTIVITY_STORAGE_KEY = 'thinkgrow-admin:last-activity';
const ACTIVITY_WRITE_THROTTLE_MS = 5 * 1000;
const ACTIVITY_EVENTS = ['pointerdown', 'keydown', 'wheel', 'touchstart'] as const;

export interface SessionActivityHooks {
  onIdle: () => void | Promise<void>;
  pingServer: () => void | Promise<void>;
  touchServer: () => void | Promise<void>;
  now?: () => number;
}

export interface SessionActivityController {
  start: () => void;
  stop: () => void;
  running: () => boolean;
  noteActivity: () => void;
  noteServerRequest: () => void;
  check: () => Promise<void>;
}

function readShared(): number {
  try {
    const value = Number(window.localStorage.getItem(ACTIVITY_STORAGE_KEY));
    return Number.isFinite(value) ? value : 0;
  } catch {
    return 0;
  }
}

function writeShared(value: number) {
  try {
    window.localStorage.setItem(ACTIVITY_STORAGE_KEY, String(value));
  } catch {
    // Private windows may block storage; this tab still tracks its own input.
  }
}

export function createSessionActivity(hooks: SessionActivityHooks): SessionActivityController {
  const now = hooks.now || (() => Date.now());
  let lastActivity = 0;
  let lastWritten = 0;
  let lastServerRequest = 0;
  let idleTimer: number | null = null;
  let warmTimer: number | null = null;
  let firing = false;

  const lastActivityAt = () => Math.max(lastActivity, readShared());

  function noteActivity() {
    const at = now();
    lastActivity = at;
    if (at - lastWritten >= ACTIVITY_WRITE_THROTTLE_MS) {
      lastWritten = at;
      writeShared(at);
    }
  }

  function noteServerRequest() {
    lastServerRequest = now();
  }

  async function check() {
    if (idleTimer === null || firing) return;
    const at = now();
    const activeAt = lastActivityAt();
    if (at - activeAt >= IDLE_LOGOUT_MS) {
      firing = true;
      stop();
      try {
        await hooks.onIdle();
      } finally {
        firing = false;
      }
      return;
    }
    // The operator is working but has not reached the server lately: keep the
    // server-side idle clock in step so it does not end the session early.
    if (activeAt > lastServerRequest && at - lastServerRequest >= SERVER_TOUCH_MS) {
      lastServerRequest = at;
      try {
        await hooks.touchServer();
      } catch {
        // A 401 here is reported by the request layer as an expired session.
      }
    }
  }

  const onInput = () => noteActivity();
  const onVisible = () => {
    if (document.visibilityState === 'visible') void check();
  };

  function start() {
    if (idleTimer !== null) return;
    noteActivity();
    lastServerRequest = now();
    for (const name of ACTIVITY_EVENTS) window.addEventListener(name, onInput, { capture: true, passive: true });
    document.addEventListener('visibilitychange', onVisible);
    idleTimer = window.setInterval(() => void check(), IDLE_CHECK_MS);
    warmTimer = window.setInterval(() => void hooks.pingServer(), KEEP_WARM_MS);
  }

  function stop() {
    if (idleTimer !== null) window.clearInterval(idleTimer);
    if (warmTimer !== null) window.clearInterval(warmTimer);
    idleTimer = null;
    warmTimer = null;
    for (const name of ACTIVITY_EVENTS) window.removeEventListener(name, onInput, { capture: true });
    document.removeEventListener('visibilitychange', onVisible);
  }

  return { start, stop, running: () => idleTimer !== null, noteActivity, noteServerRequest, check };
}
