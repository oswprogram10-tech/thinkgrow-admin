// The console must never call the browser's own confirm()/alert()/prompt():
// embedded browsers do not show them. Dialogs go through confirm-dialog.ts.
import { readFileSync } from 'node:fs';

const source = readFileSync(new URL('./src/main.ts', import.meta.url), 'utf8');
const found = [];
source.split('\n').forEach((line, index) => {
  const code = line.replace(/\/\/.*$/, '');
  if (/(^|[^\w.$])(confirm|alert|prompt)\s*\(/.test(code) || /\bwindow\.(confirm|alert|prompt)\s*\(/.test(code)) {
    found.push(`${index + 1}: ${line.trim()}`);
  }
});
if (found.length > 0) {
  console.error('[FAIL] native dialog call in main.ts:\n' + found.join('\n'));
  process.exit(1);
}
console.log('No native confirm/alert/prompt calls in main.ts.');
