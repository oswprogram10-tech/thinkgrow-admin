// Row actions: one visible button per table row, the rest behind a "more"
// menu. The menu is position:fixed so it is never clipped by the table or the
// paper, and opens upward when the bottom strip would cover it.

export interface RowMenuItem {
  label: string;
  className: string;
  attrs?: Record<string, string>;
}

const esc = (value: string): string => String(value)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;').replace(/'/g, '&#039;');

// Pure: builds the "more" button and its (hidden) menu. Every dynamic value is escaped.
export function rowMenu(label: string, items: RowMenuItem[]): string {
  if (items.length === 0) return '';
  const list = items.map((item) => {
    const attrs = Object.entries(item.attrs || {})
      .map(([k, v]) => ` ${esc(k)}="${esc(v)}"`).join('');
    return `<button type="button" role="menuitem" class="${esc(item.className)}"${attrs}>${esc(item.label)}</button>`;
  }).join('');
  return `<button class="btn btn-secondary btn-sm btn-icon" type="button" aria-haspopup="menu" aria-expanded="false" aria-label="${esc(label)} 더보기" data-menu>`
    + '<svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="2.2"/><circle cx="12" cy="12" r="2.2"/><circle cx="19" cy="12" r="2.2"/></svg>'
    + `</button><div class="menu" role="menu" hidden>${list}</div>`;
}

// Height of the bottom room strip the menu must not hide behind.
const BOTTOM_STRIP = 90;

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

function openMenu(trigger: HTMLElement): void {
  const menu = trigger.nextElementSibling as HTMLElement | null;
  if (!menu || !menu.classList.contains('menu')) return;
  closeRowMenus();
  menu.hidden = false;
  trigger.setAttribute('aria-expanded', 'true');
  const r = trigger.getBoundingClientRect();
  const mh = menu.offsetHeight;
  const mw = menu.offsetWidth;
  menu.style.left = `${Math.max(8, Math.min(r.right - mw, window.innerWidth - mw - 8))}px`;
  menu.style.top = `${r.bottom + 6 + mh > window.innerHeight - BOTTOM_STRIP ? r.top - 6 - mh : r.bottom + 6}px`;
  menu.querySelector<HTMLElement>('[role="menuitem"]')?.focus();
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
    closeRowMenus();
  }, true);
  // Phone browsers resize the height as the address bar moves; only a width change closes the menu.
  let lastWidth = window.innerWidth;
  window.addEventListener('resize', () => {
    if (window.innerWidth === lastWidth) return;
    lastWidth = window.innerWidth;
    closeRowMenus();
  });
}
