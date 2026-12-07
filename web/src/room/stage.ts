// Glue between the page (main.ts) and the 3D room (scene.ts). It uses no three.js itself.
// scene.ts is loaded with a dynamic import() only after the sign-in, and only when the browser
// can make a WebGL context. Any failure leaves the 2D screens exactly as they are.
import { ROOM_LABEL, visibleRooms, type RoomCounts, type RoomId } from './rooms';
import type { RoomHandle, SheetRect } from './scene';

export interface StageDeps {
  currentRoom(): RoomId;
  canReadSchools(): boolean;
  canReviewGames(): boolean;
  counts(): RoomCounts;
  // The user chose a room through the 3D room (a board, a drag, an arrow key or a home side button).
  pick(room: RoomId): void;
  // True while a modal, confirm dialog or row menu is open.
  isBlocked(): boolean;
}

const BODY_3D = 'room-3d';
const BODY_ARRIVED = 'room-arrived';

let handle: RoomHandle | null = null;
let epoch = 0; // a stop() during the import bumps this and cancels the start
let pending = false;
let unavailable = false; // no WebGL, or the chunk failed: do not try again this page load
let deps: StageDeps | null = null;
let cleanup: (() => void) | null = null;

function canvasEl(): HTMLCanvasElement | null {
  return document.getElementById('room-stage') as HTMLCanvasElement | null;
}

function hasWebGl(): boolean {
  try {
    const probe = document.createElement('canvas');
    const gl = (probe.getContext('webgl2') || probe.getContext('webgl')) as WebGLRenderingContext | null;
    if (!gl) return false;
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    return true;
  } catch {
    return false;
  }
}

function setArrived(room: RoomId, rect: SheetRect | null): void {
  const root = document.documentElement;
  if (rect) {
    root.style.setProperty('--sheet-left', `${rect.left}px`);
    root.style.setProperty('--sheet-top', `${rect.top}px`);
    root.style.setProperty('--sheet-width', `${rect.width}px`);
    root.style.setProperty('--sheet-height', `${rect.height}px`);
  }
  document.body.classList.add(BODY_ARRIVED);
  document.body.dataset.roomArrived = room;
}

function clearArrived(): void {
  document.body.classList.remove(BODY_ARRIVED);
  delete document.body.dataset.roomArrived;
}

// Arrow keys turn the room unless the keys belong to something else on the page.
const KEY_IGNORE = 'input, textarea, select, [contenteditable], [role="menu"], [role="dialog"], dialog, .menu, .modal-backdrop, .tab-nav';

function installKeys(): () => void {
  const onKey = (event: KeyboardEvent) => {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (!handle || !deps || deps.isBlocked()) return;
    const target = event.target instanceof Element ? event.target : null;
    if (target?.closest(KEY_IGNORE)) return;
    event.preventDefault();
    handle.step(event.key === 'ArrowLeft' ? -1 : 1);
  };
  document.addEventListener('keydown', onKey);
  return () => document.removeEventListener('keydown', onKey);
}

const CHEVRON_LEFT = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m15 5-7 7 7 7"/></svg>';
const CHEVRON_RIGHT = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m9 5 7 7-7 7"/></svg>';

// The side buttons only show on the home wall (style.css), where there is no list to confuse them
// with; in a room the bottom strip does the same job. They name the wall they turn to, so they
// read as "go to that room" and not as part of the page.
let sideButtons: HTMLButtonElement[] = [];

function labelSideButtons(): void {
  if (!deps || sideButtons.length !== 2) return;
  const rooms = visibleRooms(deps.canReadSchools(), deps.canReviewGames());
  const k = Math.max(0, rooms.indexOf('home'));
  const prev = rooms[(k - 1 + rooms.length) % rooms.length];
  const next = rooms[(k + 1) % rooms.length];
  const [left, right] = sideButtons;
  left.innerHTML = `${CHEVRON_LEFT}<span>${ROOM_LABEL[prev]}</span>`;
  right.innerHTML = `<span>${ROOM_LABEL[next]}</span>${CHEVRON_RIGHT}`;
  left.setAttribute('aria-label', `왼쪽 ${ROOM_LABEL[prev]} 벽으로`);
  right.setAttribute('aria-label', `오른쪽 ${ROOM_LABEL[next]} 벽으로`);
}

function installSideButtons(): () => void {
  const make = (dir: 1 | -1) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = `room-step ${dir < 0 ? 'prev' : 'next'}`;
    button.addEventListener('click', () => {
      if (deps?.isBlocked()) return;
      handle?.step(dir);
    });
    document.body.appendChild(button);
    return button;
  };
  sideButtons = [make(-1), make(1)];
  labelSideButtons();
  return () => { sideButtons.forEach((button) => button.remove()); sideButtons = []; };
}

export function stageIsOn(): boolean {
  return handle !== null;
}

export async function stageStart(next: StageDeps): Promise<void> {
  deps = next;
  if (handle || pending || unavailable) return;
  const canvas = canvasEl();
  if (!canvas) return;
  if (!hasWebGl()) { unavailable = true; return; }
  const token = ++epoch;
  pending = true;
  try {
    const scene = await import('./scene');
    if (token !== epoch) return; // stopped while loading
    const rooms = visibleRooms(next.canReadSchools(), next.canReviewGames());
    const created = scene.createRoom(canvas, {
      onArrive: setArrived,
      onLeave: clearArrived,
      onPick: (room) => deps?.pick(room),
      isBlocked: () => !!deps?.isBlocked(),
    }, { rooms, counts: next.counts() });
    if (token !== epoch) { created.destroy(); return; }
    handle = created;
    canvas.hidden = false;
    document.body.classList.add(BODY_3D);
    const removeKeys = installKeys();
    const removeButtons = installSideButtons();
    const themeWatcher = new MutationObserver(() => handle?.applyTheme());
    themeWatcher.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    cleanup = () => {
      removeKeys();
      removeButtons();
      themeWatcher.disconnect();
    };
    handle.go(next.currentRoom(), { instant: true });
  } catch (error) {
    // No WebGL after all, or the chunk did not load: stay with the 2D screens.
    console.warn('3D room unavailable, using the 2D screens.', error);
    unavailable = true;
    stageStop();
  } finally {
    pending = false;
  }
}

// Keep the walls and the board numbers in step with permissions and counts.
export function stageSync(): void {
  if (!handle || !deps) return;
  handle.setRooms(visibleRooms(deps.canReadSchools(), deps.canReviewGames()));
  handle.setCounts(deps.counts());
  labelSideButtons();
}

export function stageGo(room: RoomId): void {
  handle?.go(room);
}

export function stageStop(): void {
  epoch += 1; // cancels a start that is still importing
  const live = handle;
  handle = null;
  cleanup?.();
  cleanup = null;
  live?.destroy();
  const canvas = canvasEl();
  if (canvas) canvas.hidden = true;
  document.body.classList.remove(BODY_3D);
  clearArrived();
  const root = document.documentElement;
  for (const name of ['--sheet-left', '--sheet-top', '--sheet-width', '--sheet-height']) root.style.removeProperty(name);
}
