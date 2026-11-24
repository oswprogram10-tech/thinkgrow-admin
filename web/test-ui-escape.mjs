/**
 * R05 모의 응답 UI 이스케이프 검증 시험 (Mock Response UI Escaping Test)
 * 브라우저 환경에서 서버 오류 응답 또는 사용자 입력에 악의적인 합성 HTML 태그가 포함되어 있더라도
 * escapeHtml()을 거친 결과물이 활성 HTML 요소로 실행되지 않고 순수 텍스트로 이스케이프되는지 검증합니다.
 */

function escapeHtml(text) {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

const maliciousPayloads = [
  '<script>window.__xss_executed = true;</script>',
  '<img src="invalid-image" onerror="window.__xss_executed = true;" />',
  '<svg onload="window.__xss_executed = true;" />',
  'admin@thinkgrow.app<b onmouseover="alert(1)">hover</b>',
];

let failed = false;

for (const payload of maliciousPayloads) {
  const escaped = escapeHtml(payload);
  if (escaped.includes('<script>') || escaped.includes('<img') || escaped.includes('<svg') || escaped.includes('<b')) {
    console.error(`[FAIL] Unescaped HTML tag found in: ${escaped}`);
    failed = true;
  }
  if (!escaped.includes('&lt;') && payload.includes('<')) {
    console.error(`[FAIL] Failed to escape '<' in: ${payload}`);
    failed = true;
  }
}

// Row menu labels and the confirm dialog text must stay text: the menu markup
// is escaped, and the dialog never uses innerHTML (it sets textContent).
{
  const { readFileSync, mkdtempSync, writeFileSync, rmSync } = await import('node:fs');
  const { tmpdir } = await import('node:os');
  const { join } = await import('node:path');
  const { pathToFileURL } = await import('node:url');
  const ts = (await import('typescript')).default;
  const dir = mkdtempSync(join(tmpdir(), 'ui-escape-'));
  try {
    const load = async (name) => {
      const src = readFileSync(new URL(`./src/${name}.ts`, import.meta.url), 'utf8');
      const file = join(dir, `${name}.mjs`);
      writeFileSync(file, ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 } }).outputText);
      return import(pathToFileURL(file).href);
    };
    const { rowMenu } = await load('row-menu');
    for (const payload of maliciousPayloads) {
      const html = rowMenu(payload, [{ label: payload, className: 'x', attrs: { 'data-id': payload } }]);
      if (/<script|<img|<svg onload|<b /.test(html)) {
        console.error(`[FAIL] Unescaped row menu markup for: ${payload}`);
        failed = true;
      }
    }
    const dialogSource = readFileSync(new URL('./src/confirm-dialog.ts', import.meta.url), 'utf8');
    if (/innerHTML|outerHTML|insertAdjacentHTML/.test(dialogSource) || !dialogSource.includes('.textContent =')) {
      console.error('[FAIL] confirm-dialog.ts must set text with textContent only');
      failed = true;
    }
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

if (failed) {
  process.exit(1);
} else {
  console.log('ALL HTML escaping security tests passed! (모의 응답 UI 이스케이프 검증 완료)');
}
