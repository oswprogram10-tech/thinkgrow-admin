// Plain-Korean words for values and errors that come from the server or Firebase.
// Pure functions only, so the unit test can run them in Node.

const HANGUL = /[가-힣]/;

// The server already writes most messages in Korean. Some answers (framework errors,
// revision conflicts) are English sentences meant for developers: show a Korean
// sentence chosen by the HTTP status instead.
export function apiErrorText(status: number, code: string | undefined, message: string | undefined): string {
  const text = (message || '').trim();
  if (text && HANGUL.test(text)) return text;
  if (status === 409 || code === 'CONFLICT') return '다른 곳에서 먼저 바뀌었습니다. 목록을 새로 불러온 뒤 다시 시도해 주세요.';
  if (status === 404) return '대상을 찾을 수 없습니다. 이미 지워졌거나 바뀌었을 수 있습니다.';
  if (status === 403) return '이 작업을 할 권한이 없습니다.';
  if (status === 401) return '로그인이 필요합니다. 다시 로그인해 주세요.';
  if (status === 400 || status === 422) return '입력한 값을 확인해 주세요.';
  if (status === 429) return '요청이 너무 많습니다. 잠시 뒤 다시 시도해 주세요.';
  if (status >= 500) return '서버가 잠시 응답하지 않습니다. 잠시 뒤 다시 시도해 주세요.';
  return '요청을 처리하지 못했습니다. 잠시 뒤 다시 시도해 주세요.';
}

// Firebase sign-in errors carry codes like "auth/wrong-password" and an English message.
const LOGIN_CODES: Record<string, string> = {
  'auth/invalid-credential': '이메일 또는 비밀번호가 맞지 않습니다.',
  'auth/wrong-password': '이메일 또는 비밀번호가 맞지 않습니다.',
  'auth/user-not-found': '이메일 또는 비밀번호가 맞지 않습니다.',
  'auth/invalid-login-credentials': '이메일 또는 비밀번호가 맞지 않습니다.',
  'auth/invalid-email': '이메일 주소 형식을 확인해 주세요.',
  'auth/missing-password': '비밀번호를 입력해 주세요.',
  'auth/user-disabled': '사용이 중지된 계정입니다. 관리 책임자에게 문의해 주세요.',
  'auth/too-many-requests': '로그인 시도가 너무 많아 잠시 막혔습니다. 잠시 뒤 다시 시도해 주세요.',
  'auth/network-request-failed': '인터넷 연결을 확인한 뒤 다시 시도해 주세요.',
};

export function loginErrorText(err: { code?: string; message?: string } | null | undefined): string {
  const code = err?.code || '';
  if (code === 'ADMIN_NOT_ACTIVE') {
    return '관리자 명부에 없거나 사용이 중지된 계정입니다. 교사·학생 계정으로는 관리실에 들어올 수 없습니다.';
  }
  if (code === 'ORIGIN_MISMATCH') return '허용되지 않은 주소에서 연 화면입니다. 관리실 주소로 다시 접속해 주세요.';
  if (LOGIN_CODES[code]) return LOGIN_CODES[code];
  if (code.startsWith('auth/')) return '로그인하지 못했습니다. 이메일과 비밀번호를 확인해 주세요.';
  const text = (err?.message || '').trim();
  if (text && HANGUL.test(text)) return text;
  return '로그인하지 못했습니다. 관리자 정보를 확인해 주세요.';
}

// Teacher join request states: [label, badge class].
export const JOIN_STATUS: Record<string, [string, string]> = {
  pending: ['대기 중', 'badge-pending'],
  approved: ['승인됨', 'badge-approved'],
  rejected: ['반려됨', 'badge-rejected'],
  revoked: ['승인 취소', 'badge-revoked'],
  completing: ['계정 생성 중', 'badge-info'],
  completed: ['가입 완료', 'badge-active'],
  withdrawn: ['신청 취소', 'badge-archived'],
  expired: ['기한 지남', 'badge-archived'],
};

export function joinStatusLabel(status: string): [string, string] {
  return JOIN_STATUS[status] || ['알 수 없음', 'badge-info'];
}

// Times are stored in UTC. The console shows them in Korea time (KST, UTC+9, no
// daylight saving), whatever time zone the operator's computer is set to.
const KST_OFFSET_MS = 9 * 60 * 60 * 1000;

function koreaIso(iso: string | null | undefined): string | null {
  if (!iso) return null;
  // A time without a zone ("2026-12-07T04:31:47") is UTC on the server.
  const text = /T\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/.test(iso) ? `${iso}Z` : iso;
  const ms = Date.parse(text);
  if (Number.isNaN(ms)) return null;
  return new Date(ms + KST_OFFSET_MS).toISOString();
}

// "2026-12-07T04:31:47.236890+00:00" -> "2026-12-07 13:31"
export function shortDateTime(iso: string | null | undefined): string {
  const kst = koreaIso(iso);
  if (!kst) return iso ? iso.slice(0, 16).replace('T', ' ') : '-';
  return kst.slice(0, 16).replace('T', ' ');
}

// "2027-01-06T20:00:00+00:00" -> "2027-01-07"
export function shortDate(iso: string | null | undefined): string {
  const kst = koreaIso(iso);
  if (!kst) return iso ? iso.slice(0, 10) : '-';
  return kst.slice(0, 10);
}

// "2026-12-07T04:31:47Z" -> "13:31"
export function shortTime(iso: string | null | undefined): string {
  const kst = koreaIso(iso);
  return kst ? kst.slice(11, 16) : '-';
}
