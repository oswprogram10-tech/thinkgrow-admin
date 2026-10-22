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

if (failed) {
  process.exit(1);
} else {
  console.log('ALL HTML escaping security tests passed! (모의 응답 UI 이스케이프 검증 완료)');
}
