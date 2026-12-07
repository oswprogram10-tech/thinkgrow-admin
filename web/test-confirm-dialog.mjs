// Unit checks for the in-page confirmation view model and the row menu markup.
// Runs the TypeScript sources in Node (no DOM); the pure functions need none.
import assert from 'node:assert/strict';
import { readFileSync, mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import ts from 'typescript';

const dir = mkdtempSync(join(tmpdir(), 'confirm-dialog-'));
async function load(name) {
  const source = readFileSync(new URL(`./src/${name}.ts`, import.meta.url), 'utf8');
  const js = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 },
  }).outputText;
  const file = join(dir, `${name}.mjs`);
  writeFileSync(file, js);
  return import(pathToFileURL(file).href);
}

try {
  const { confirmViewModel } = await load('confirm-dialog');
  const { rowMenu, isBoxVisible } = await load('row-menu');

  // danger: red button, focus starts on cancel
  const danger = confirmViewModel({ title: '폐기할까요?', danger: true });
  assert.equal(danger.okClass, 'btn btn-danger');
  assert.equal(danger.firstFocus, 'cancel');
  assert.equal(danger.eyebrowDanger, true);

  // plain: primary button, focus starts on ok
  const plain = confirmViewModel({ title: '지정할까요?' });
  assert.equal(plain.okClass, 'btn btn-primary');
  assert.equal(plain.firstFocus, 'ok');
  assert.equal(plain.eyebrowDanger, false);

  // defaults
  assert.equal(plain.okLabel, '확인');
  assert.equal(plain.cancelLabel, '취소');
  assert.equal(plain.eyebrow, '확인');
  assert.equal(plain.text, '');
  assert.equal(plain.hasInput, false);
  assert.equal(plain.showCancel, true);

  // explicit labels win; empty label falls back to the default
  const custom = confirmViewModel({ title: 't', okLabel: '폐기하기', cancelLabel: '아니요', eyebrow: '되돌릴 수 없음' });
  assert.equal(custom.okLabel, '폐기하기');
  assert.equal(custom.cancelLabel, '아니요');
  assert.equal(custom.eyebrow, '되돌릴 수 없음');
  assert.equal(confirmViewModel({ title: 't', okLabel: '' }).okLabel, '확인');

  // an input field takes the first focus, even for danger
  assert.equal(confirmViewModel({ title: 't', danger: true }, { hasInput: true }).firstFocus, 'input');
  assert.equal(confirmViewModel({ title: 't' }, { hasInput: true }).firstFocus, 'input');

  // alert: one button only
  assert.equal(confirmViewModel({ title: 't' }, { showCancel: false }).showCancel, false);

  // row menu: nothing without items; items keep class and data-id
  assert.equal(rowMenu('학교', []), '');
  const html = rowMenu('합성초등학교', [
    { label: '정보 수정', className: 'btn-edit-school', attrs: { 'data-id': 'school-1' } },
  ]);
  assert(html.includes('aria-haspopup="menu"'));
  assert(html.includes('aria-expanded="false"'));
  assert(html.includes('aria-label="합성초등학교 더보기"'));
  assert(html.includes('role="menu" hidden'));
  assert(html.includes('<button type="button" role="menuitem" class="btn-edit-school" data-id="school-1">정보 수정</button>'));

  // a row menu can carry a visible word instead of "⋯"; its name keeps that word
  const named = rowMenu('합성<초>', [{ label: '정보 수정', className: 'btn-edit-school' }], '관리');
  assert(named.includes('aria-label="합성&lt;초&gt; 관리"'));
  assert(named.includes('btn-menu-text'));
  assert(named.includes('>관리<svg'));
  assert(!named.includes('<circle'));

  // row menu follows its row while the list scrolls; it closes only once the
  // "more" button is out of every clipping box (paper, table, window).
  const win = { top: 0, left: 0, bottom: 710, right: 1280 };
  const paper = { top: 140, left: 100, bottom: 690, right: 1180 };
  const btn = (top) => ({ top, bottom: top + 36, left: 1100, right: 1136 });
  assert.equal(isBoxVisible(btn(300), [win, paper]), true);
  assert.equal(isBoxVisible(btn(120), [win, paper]), true, 'partly visible at the paper top stays open');
  assert.equal(isBoxVisible(btn(100), [win, paper]), false, 'scrolled above the paper closes');
  assert.equal(isBoxVisible(btn(700), [win, paper]), false, 'under the bottom strip closes');
  assert.equal(isBoxVisible(btn(300), [win]), true);

  console.log('Confirm dialog and row menu unit tests passed.');
} finally {
  rmSync(dir, { recursive: true, force: true });
}
