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
    toggle.setAttribute('aria-pressed', String(next === 'dark'));
    toggle.textContent = next === 'dark' ? '밝은 화면' : '어두운 화면';
  }
}

export function themeToggleHtml(): string {
  const dark = getTheme() === 'dark';
  return `<button id="theme-toggle" class="theme-toggle" type="button" aria-pressed="${dark}">${dark ? '밝은 화면' : '어두운 화면'}</button>`;
}

export function bindThemeToggle(root: ParentNode = document): void {
  const toggle = root.querySelector<HTMLButtonElement>('#theme-toggle');
  if (!toggle) return;
  toggle.addEventListener('click', () => {
    document.documentElement.classList.add('theme-transition');
    setTheme(getTheme() === 'dark' ? 'light' : 'dark');
  });
}
