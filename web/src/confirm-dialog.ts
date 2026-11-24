// In-page confirmation dialogs. The browser's own confirm()/alert() do not
// show in embedded browsers and cannot match the console's look, so every ask
// goes through one <dialog id="app-confirm"> that lives on <body>, outside
// #app, so render() never wipes it. All text is set with textContent.

export interface ConfirmOptions {
  title: string;
  text?: string;
  okLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
  eyebrow?: string;
}

export interface ConfirmInput {
  label: string;
  placeholder?: string;
  maxLength: number;
}

export interface ConfirmViewModel {
  eyebrow: string;
  title: string;
  text: string;
  okLabel: string;
  cancelLabel: string;
  okClass: string;
  eyebrowDanger: boolean;
  hasInput: boolean;
  showCancel: boolean;
  firstFocus: 'input' | 'cancel' | 'ok';
}

// Pure: decides the words, the button class and where focus starts.
export function confirmViewModel(
  opts: ConfirmOptions,
  extra: { hasInput?: boolean; showCancel?: boolean } = {},
): ConfirmViewModel {
  const danger = !!opts.danger;
  const hasInput = !!extra.hasInput;
  return {
    eyebrow: opts.eyebrow ?? '확인',
    title: opts.title,
    text: opts.text ?? '',
    okLabel: opts.okLabel || '확인',
    cancelLabel: opts.cancelLabel || '취소',
    okClass: danger ? 'btn btn-danger' : 'btn btn-primary',
    eyebrowDanger: danger,
    hasInput,
    showCancel: extra.showCancel !== false,
    firstFocus: hasInput ? 'input' : danger ? 'cancel' : 'ok',
  };
}

interface Elements {
  dialog: HTMLDialogElement;
  form: HTMLFormElement;
  eyebrow: HTMLElement;
  title: HTMLElement;
  text: HTMLElement;
  inputWrap: HTMLElement;
  inputLabel: HTMLLabelElement;
  input: HTMLInputElement;
  cancel: HTMLButtonElement;
  ok: HTMLButtonElement;
}

let els: Elements | null = null;
let settle: ((ok: boolean) => void) | null = null;

function ensureDialog(): Elements {
  if (els && els.dialog.isConnected) return els;
  const make = <K extends keyof HTMLElementTagNameMap>(tag: K, id?: string, cls?: string) => {
    const el = document.createElement(tag);
    if (id) el.id = id;
    if (cls) el.className = cls;
    return el;
  };
  const dialog = make('dialog', 'app-confirm', 'confirm');
  dialog.setAttribute('aria-labelledby', 'confirm-title');
  dialog.setAttribute('aria-describedby', 'confirm-text');
  const form = make('form');
  form.noValidate = true;
  const body = make('div', undefined, 'confirm-body');
  const eyebrow = make('p', 'confirm-eyebrow', 'eyebrow');
  const title = make('h2', 'confirm-title');
  const text = make('p', 'confirm-text');
  const inputWrap = make('div', undefined, 'confirm-field');
  const inputLabel = make('label');
  inputLabel.htmlFor = 'confirm-input';
  const input = make('input', 'confirm-input', 'search-input');
  input.type = 'text';
  inputWrap.append(inputLabel, input);
  body.append(eyebrow, title, text, inputWrap);
  const foot = make('div', undefined, 'confirm-foot');
  const cancel = make('button', 'confirm-cancel', 'btn');
  cancel.type = 'button';
  const ok = make('button', 'confirm-ok', 'btn btn-primary');
  ok.type = 'submit';
  foot.append(cancel, ok);
  form.append(body, foot);
  dialog.append(form);
  document.body.append(dialog);
  els = { dialog, form, eyebrow, title, text, inputWrap, inputLabel, input, cancel, ok };
  return els;
}

function open(
  opts: ConfirmOptions,
  input?: ConfirmInput,
  showCancel = true,
): Promise<{ ok: boolean; value: string }> {
  // A new ask while one is open cancels the old one.
  if (settle) settle(false);
  const e = ensureDialog();
  const vm = confirmViewModel(opts, { hasInput: !!input, showCancel });
  let opener = document.activeElement as HTMLElement | null;
  // A row-menu item is hidden once the menu closes; return to its "more" button.
  const menuOf = opener?.closest('.menu');
  if (menuOf && menuOf.previousElementSibling instanceof HTMLElement) opener = menuOf.previousElementSibling;

  e.eyebrow.textContent = vm.eyebrow;
  e.eyebrow.style.color = vm.eyebrowDanger ? 'var(--adm-danger)' : '';
  e.title.textContent = vm.title;
  e.text.textContent = vm.text;
  e.text.hidden = !vm.text;
  e.ok.textContent = vm.okLabel;
  e.ok.className = vm.okClass;
  e.cancel.textContent = vm.cancelLabel;
  e.cancel.hidden = !vm.showCancel;
  e.inputWrap.hidden = !vm.hasInput;
  e.input.value = '';
  if (input) {
    e.inputLabel.textContent = input.label;
    e.input.placeholder = input.placeholder ?? '';
    e.input.maxLength = input.maxLength;
  }

  return new Promise((resolve) => {
    const ctl = new AbortController();
    const sig = { signal: ctl.signal };
    let done = false;
    const finish = (ok: boolean) => {
      if (done) return;
      done = true;
      const value = input ? e.input.value.trim() : '';
      ctl.abort();
      settle = null;
      if (e.dialog.open) e.dialog.close();
      if (opener && opener.isConnected && typeof opener.focus === 'function') opener.focus();
      resolve({ ok, value });
    };
    settle = finish;
    e.form.addEventListener('submit', (ev) => { ev.preventDefault(); finish(true); }, sig);
    e.cancel.addEventListener('click', () => finish(false), sig);
    e.dialog.addEventListener('cancel', (ev) => { ev.preventDefault(); finish(false); }, sig);
    // A click on the backdrop lands on the dialog element itself.
    e.dialog.addEventListener('click', (ev) => { if (ev.target === e.dialog) finish(false); }, sig);
    e.dialog.showModal();
    (vm.firstFocus === 'input' ? e.input : vm.firstFocus === 'cancel' ? e.cancel : e.ok).focus();
  });
}

export async function appConfirm(opts: ConfirmOptions): Promise<boolean> {
  return (await open(opts)).ok;
}

export function appConfirmWithInput(
  opts: ConfirmOptions & { input: ConfirmInput },
): Promise<{ ok: boolean; value: string }> {
  return open(opts, opts.input);
}

export async function appAlert(opts: ConfirmOptions): Promise<void> {
  await open({ eyebrow: '알림', ...opts }, undefined, false);
}

// True while a confirmation is on screen (background refresh must not redraw).
export function confirmIsOpen(): boolean {
  return !!document.querySelector('dialog.confirm[open]');
}
