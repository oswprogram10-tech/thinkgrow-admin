// Row actions: one visible button per table row, the rest behind a "more"
// menu. The menu is position:fixed so it is never clipped by the table or the
// paper, opens upward when the bottom strip would cover it, and follows its
// row while the list scrolls.

export interface RowMenuItem {
  label: string;
  className: string;
  attrs?: Record<string, string>;
}

const esc = (value: string): string => String(value)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;').replace(/'/g, '&#039;');

const CHEVRON_DOWN = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';

// Pure: builds the "more" button and its (hidden) menu. Every dynamic value is escaped.
// With `text`, the button shows that word and a down arrow instead of "⋯", for rows whose menu
// holds main tasks people must be able to find (e.g. a school's "관리").
export function rowMenu(label: string, items: RowMenuItem[], text?: string): string {
  if (items.length === 0) return '';
  const list = items.map((item) => {
    const attrs = Object.entries(item.attrs || {})
      .map(([k, v]) => ` ${esc(k)}="${esc(v)}"`).join('');
    return `<button type="button" role="menuitem" class="${esc(item.className)}"${attrs}>${esc(item.label)}</button>`;
  }).join('');
  const menu = `<div class="menu" role="menu" hidden>${list}</div>`;
  if (text) {
    return `<button class="btn btn-secondary btn-sm btn-menu-text" type="button" aria-haspopup="menu" aria-expanded="false" aria-label="${esc(label)} ${esc(text)}" data-menu>`
      + `${esc(text)}${CHEVRON_DOWN}</button>${menu}`;
  }
  return `<button class="btn btn-secondary btn-sm btn-icon" type="button" aria-haspopup="menu" aria-expanded="false" aria-label="${esc(label)} 더보기" data-menu>`
    + '<svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="2.2"/><circle cx="12" cy="12" r="2.2"/><circle cx="19" cy="12" r="2.2"/></svg>'
    + `</button>${menu}`;
}

// Height of the bottom room strip the menu must not hide behind, when it
// cannot be measured. On phones the strip is two rows, so measure it.
const BOTTOM_STRIP = 90;
function usableBottom(): number {
  const strip = document.querySelector<HTMLElement>('.tab-nav');
  const top = strip && strip.offsetParent !== null ? strip.getBoundingClientRect().top : window.innerHeight;
  return Math.min(window.innerHeight - BOTTOM_STRIP, top - 8);
}

function openMenuEl(): HTMLElement | null {
  return document.querySelector<HTMLElement>('.menu:not([hidden])');
}

export function hasOpenRowMenu(): boolean {
  return !!openMenuEl();
}

function triggerOf(menu: Element | null): HTMLElement | null {
  const prev = menu?.previousElementSibling;
  return prev instanceof HTMLElement && prev.hasAttribute('data-menu') ? prev : null;
}

export function closeRowMenus(returnFocus = false): void {
  const trigger = triggerOf(openMenuEl());
  document.querySelectorAll<HTMLElement>('.menu').forEach((m) => { m.hidden = true; });
  document.querySelectorAll('[data-menu]').forEach((b) => b.setAttribute('aria-expanded', 'false'));
  if (returnFocus && trigger && trigger.isConnected) trigger.focus();
}

// Where the menu goes: under the trigger, or above it when the bottom strip
// would cover it. Kept inside the window on both sides.
function placeMenu(trigger: HTMLElement, menu: HTMLElement): void {
  const r = trigger.getBoundingClientRect();
  const mh = menu.offsetHeight;
  const mw = menu.offsetWidth;
  menu.style.left = `${Math.max(8, Math.min(r.right - mw, window.innerWidth - mw - 8))}px`;
  menu.style.top = `${r.bottom + 6 + mh > usableBottom() ? r.top - 6 - mh : r.bottom + 6}px`;
}

// Pure: is any part of the trigger still inside every clipping box (the
// scrolling paper, the table, the window)? Boxes are {top,bottom,left,right}.
export interface Box { top: number; bottom: number; left: number; right: number }
export function isBoxVisible(target: Box, clips: Box[]): boolean {
  return clips.every((c) => target.bottom > c.top && target.top < c.bottom
    && target.right > c.left && target.left < c.right);
}

function clipBoxes(el: HTMLElement): Box[] {
  const boxes: Box[] = [{ top: 0, left: 0, bottom: usableBottom(), right: window.innerWidth }];
  for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
    const style = getComputedStyle(p);
    if (/(auto|scroll|hidden|clip)/.test(style.overflowX + style.overflowY)) boxes.push(p.getBoundingClientRect());
  }
  // A row that slides under the table's header row (which stays put while the list scrolls) is out of sight too.
  const th = el.closest('table')?.querySelector<HTMLElement>('thead th');
  if (th && !el.closest('thead') && getComputedStyle(th).position === 'sticky') {
    boxes.push({ top: th.getBoundingClientRect().bottom, bottom: Infinity, left: -Infinity, right: Infinity });
  }
  return boxes;
}

// Scrolling the list moves the menu with its row; it closes only once the
// row's "more" button has scrolled out of sight (same idea as Floating UI's
// autoUpdate + hide middleware, written here without the library).
let follow = 0;
function followTrigger(): void {
  if (follow) return;
  follow = requestAnimationFrame(() => {
    follow = 0;
    const menu = openMenuEl();
    const trigger = triggerOf(menu);
    if (!menu || !trigger) return;
    if (!trigger.isConnected || !isBoxVisible(trigger.getBoundingClientRect(), clipBoxes(trigger))) {
      const hadFocus = menu.contains(document.activeElement);
      closeRowMenus();
      // Keep keyboard focus somewhere sensible instead of on a hidden item.
      if (hadFocus && trigger.isConnected) trigger.focus({ preventScroll: true });
      return;
    }
    placeMenu(trigger, menu);
  });
}

function openMenu(trigger: HTMLElement): void {
  const menu = trigger.nextElementSibling as HTMLElement | null;
  if (!menu || !menu.classList.contains('menu')) return;
  closeRowMenus();
  menu.hidden = false;
  trigger.setAttribute('aria-expanded', 'true');
  placeMenu(trigger, menu);
  menu.querySelector<HTMLElement>('[role="menuitem"]')?.focus({ preventScroll: true });
}

let installed = false;

// Document-level wiring, installed once; the rows themselves are redrawn often.
export function installRowMenus(): void {
  if (installed) return;
  installed = true;
  document.addEventListener('click', (e) => {
    const target = e.target as Element | null;
    const trigger = target?.closest<HTMLElement>('[data-menu]');
    if (trigger) {
      if (trigger.getAttribute('aria-expanded') === 'true') closeRowMenus(); else openMenu(trigger);
      return;
    }
    if (target?.closest('.menu [role="menuitem"]')) { closeRowMenus(true); return; }
    if (!target?.closest('.menu')) closeRowMenus();
  });
  document.addEventListener('keydown', (e) => {
    const target = e.target as Element | null;
    const trigger = target?.closest<HTMLElement>('[data-menu]');
    if (trigger && e.key === 'ArrowDown' && trigger.getAttribute('aria-expanded') !== 'true') {
      e.preventDefault();
      openMenu(trigger);
      return;
    }
    const menu = openMenuEl();
    if (!menu) return;
    if (e.key === 'Escape') { e.preventDefault(); closeRowMenus(true); return; }
    if (e.key === 'Tab') { closeRowMenus(); return; }
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
    const items = [...menu.querySelectorAll<HTMLElement>('[role="menuitem"]')];
    if (items.length === 0) return;
    e.preventDefault();
    const at = items.indexOf(document.activeElement as HTMLElement);
    let next: number;
    if (e.key === 'ArrowDown') next = (at + 1) % items.length;
    else if (e.key === 'ArrowUp') next = (at - 1 + items.length) % items.length;
    else if (e.key === 'Home') next = 0;
    else next = items.length - 1;
    items[next].focus();
  });
  document.addEventListener('scroll', (e) => {
    const t = e.target as Element | null;
    if (t instanceof Element && t.closest('.menu')) return;
    if (openMenuEl()) followTrigger();
  }, { capture: true, passive: true });
  // Phone browsers resize the height as the address bar moves: follow the row.
  // A width change re-flows the table, so the menu closes then.
  let lastWidth = window.innerWidth;
  window.addEventListener('resize', () => {
    if (window.innerWidth !== lastWidth) {
      lastWidth = window.innerWidth;
      closeRowMenus();
      return;
    }
    if (openMenuEl()) followTrigger();
  });
}
