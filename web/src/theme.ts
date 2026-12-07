export type Theme = 'light' | 'dark';

const STORAGE_KEY = 'thinkgrow-theme';

export function getTheme(): Theme {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'dark' ? 'dark' : 'light';
  } catch {
    return 'light';
  }
}

export function setTheme(theme: Theme): void {
  const next: Theme = theme === 'dark' ? 'dark' : 'light';
  document.documentElement.dataset.theme = next;
  try {
    localStorage.setItem(STORAGE_KEY, next);
  } catch {
    /* storage may be unavailable; the active theme still applies */
  }
  const toggle = document.getElementById('theme-toggle') as HTMLButtonElement | null;
  if (toggle) {
    const label = themeLabel(next);
    toggle.setAttribute('aria-pressed', String(next === 'dark'));
    toggle.setAttribute('aria-label', label);
    const text = toggle.querySelector('.theme-label');
    if (text) text.textContent = label;
  }
  window.dispatchEvent(new CustomEvent('admin-theme-change', { detail: { theme: next } }));
}

function themeLabel(theme: Theme): string {
  return theme === 'dark' ? '밝은 화면' : '어두운 화면';
}

const SUN_ICON = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M12 4V2m0 20v-2m8-8h2M2 12h2m13.7-5.7 1.4-1.4M4.9 19.1l1.4-1.4m0-11.4L4.9 4.9m14.2 14.2-1.4-1.4M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z"/></svg>';

export function themeToggleHtml(): string {
  const theme = getTheme();
  const label = themeLabel(theme);
  return `<button id="theme-toggle" class="btn theme-toggle" type="button" aria-pressed="${theme === 'dark'}" aria-label="${label}">${SUN_ICON}<span class="theme-label">${label}</span></button>`;
}

export function bindThemeToggle(root: ParentNode = document): void {
  const toggle = root.querySelector<HTMLButtonElement>('#theme-toggle');
  if (!toggle) return;
  toggle.addEventListener('click', () => {
    document.documentElement.classList.add('theme-transition');
    setTheme(getTheme() === 'dark' ? 'light' : 'dark');
  });
}
