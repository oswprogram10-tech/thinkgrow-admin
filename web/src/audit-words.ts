// Audit log in plain Korean: action names, results, who did it and what changed.
// Pure functions only (no DOM, no escaping): main.ts escapes everything it shows.

import { shortDate } from './messages';

// Every action the server records, grouped as the filter shows them.
export const AUDIT_ACTION_GROUPS: { group: string; actions: [string, string][] }[] = [
  { group: '학교', actions: [
    ['schools.create', '학교 등록'],
    ['schools.update', '학교 정보 수정'],
  ] },
  { group: '학교 신청', actions: [
    ['school_applications.school_created', '학교 신청으로 학교 만듦'],
    ['school_applications.approve', '학교 신청 승인'],
    ['school_applications.reject', '학교 신청 반려'],
  ] },
  { group: '학교 관리자', actions: [
    ['school_admin.assign', '학교 관리자 지정'],
    ['school_admin.deactivate', '학교 관리자 권한 해제'],
  ] },
  { group: '초대 코드', actions: [
    ['invites.issue', '초대 코드 발급'],
    ['invites.rotate', '초대 코드 회전'],
    ['invites.revoke', '초대 코드 폐기'],
  ] },
  { group: '교사 가입', actions: [
    ['teacher_application.submit', '교사 가입 신청'],
    ['teacher_application.withdraw', '교사 가입 신청 취소'],
    ['teacher_application.complete', '교사 가입 완료'],
    ['join_requests.approve', '가입 요청 승인'],
    ['join_requests.reject', '가입 요청 반려'],
    ['join_requests.revoke_approval', '가입 승인 취소'],
    ['join_requests.expire', '가입 요청 기한 지남'],
  ] },
  { group: '소속 교사', actions: [
    ['membership.link', '기존 교사 계정 연결'],
    ['membership.teacher_app_sync', '교사 앱에 소속 반영'],
    ['memberships.suspend', '소속 중지'],
    ['memberships.reactivate', '소속 다시 사용'],
  ] },
  { group: '게임 검토', actions: [
    ['game_submission.approve', '게임 승인'],
    ['game_submission.reject', '게임 거절'],
    ['game_submission.revoke', '게임 승인 철회'],
  ] },
];

const ACTION_LABEL = new Map(AUDIT_ACTION_GROUPS.flatMap((g) => g.actions));

export function auditActionLabel(action: string): string {
  return ACTION_LABEL.get(action) ?? '기타 작업';
}

// [label, badge class]
export function auditResult(result: string): [string, string] {
  if (result === 'success') return ['성공', 'badge-active'];
  if (result === 'failure' || result === 'failed') return ['실패', 'badge-rejected'];
  // Shown only when no result follows on the page (see hideFinishedStarts).
  if (result === 'started') return ['시작만 기록됨', 'badge-pending'];
  return ['알 수 없음', 'badge-info'];
}

const SYSTEM_ACTORS: Record<string, string> = {
  'system:join-request-expiry': '자동 처리 (기한 만료)',
  'system:teacher-application': '교사 본인 (가입 신청)',
  'system:teacher-registration': '교사 본인 (가입 완료)',
};

// Who did it: the operator's email when the server found one, otherwise a plain name.
export function auditActor(uid: string, email: string | null | undefined): string {
  if (email) return email;
  if (SYSTEM_ACTORS[uid]) return SYSTEM_ACTORS[uid];
  if (uid.startsWith('system:')) return '자동 처리';
  if (uid.startsWith('school_admin:')) return '학교 관리자';
  return `운영자 (${uid.slice(0, 8)}…)`;
}

const TARGET_TYPE: Record<string, string> = {
  school: '학교',
  invite: '초대 코드',
  join_request: '가입 요청',
  school_application: '학교 신청',
  game_submission: '게임',
  school_membership: '교사 소속',
  teacher: '교사',
};

export function auditTargetType(type: string): string {
  return TARGET_TYPE[type] ?? '기타';
}

// Stored state codes of schools, requests, applications, invites, games and memberships.
const STATE_WORD: Record<string, string> = {
  active: '정상',
  enrollment_closed: '가입 일시 중단',
  archived: '보관됨',
  pending: '대기 중',
  pending_review: '검토 대기',
  approved: '승인됨',
  rejected: '반려됨',
  revoked: '취소됨',
  completing: '계정 생성 중',
  completed: '가입 완료',
  withdrawn: '신청 취소',
  expired: '기한 지남',
  suspended: '소속 중지',
  legacy_unassigned: '미배정',
};

export function auditStateWord(value: unknown): string {
  const text = String(value ?? '-');
  return STATE_WORD[text] ?? text;
}

const ERROR_WORD: Record<string, string> = {
  TEACHER_APP_SYNC_FAILED: '교사 앱에 반영하지 못함',
};

// Values that mean nothing to a reader or are not secret but not useful here.
const HIDDEN_KEYS = new Set(['revision', 'email_sha256', 'approval_revision']);

type Summary = Record<string, unknown> | null | undefined;

export interface AuditSummary {
  lines: string[];
  // True when some recorded values were not put into words: the screen offers the original record.
  hasMore: boolean;
}

// Turns before/after summaries into short sentences. `schoolName` looks a school ID up.
export function auditSummary(before: Summary, after: Summary, schoolName: (id: string) => string | undefined = () => undefined): AuditSummary {
  const b = before || {};
  const a = after || {};
  const lines: string[] = [];
  const used = new Set<string>(HIDDEN_KEYS);
  const changed = (key: string) => key in a && key in b && a[key] !== b[key];
  const take = (...keys: string[]) => keys.forEach((k) => used.add(k));

  for (const key of ['status', 'state']) {
    if (changed(key)) lines.push(`상태: ${auditStateWord(b[key])} → ${auditStateWord(a[key])}`);
    else if (key in a) lines.push(`상태: ${auditStateWord(a[key])}`);
    take(key);
  }
  for (const [key, word] of [['name', '이름'], ['region', '지역'], ['institution_code', '기관 코드']] as const) {
    if (changed(key)) lines.push(`${word}: ${b[key] ?? '-'} → ${a[key] ?? '-'}`);
    else if (key in a && !(key in b)) lines.push(`${word}: ${a[key] ?? '-'}`);
    take(key);
  }
  if ('school_id' in a || 'school_name' in a) {
    const id = String(a.school_id ?? '');
    const name = (a.school_name as string | undefined) || (id ? schoolName(id) : undefined);
    lines.push(`학교: ${name || id || '-'}`);
    take('school_id', 'school_name');
  }
  if ('generation' in a) {
    lines.push('generation' in b ? `코드: 제${b.generation}세대 → 제${a.generation}세대` : `코드: 제${a.generation}세대`);
    take('generation');
  }
  if ('max_uses' in a) { lines.push(`최대 가입 정원: ${a.max_uses}명`); take('max_uses'); }
  if ('expires_at' in a) { lines.push(`유효 기한: ${shortDate(String(a.expires_at))}`); take('expires_at'); }
  if ('approval_expires_at' in a) { lines.push(`승인 유효 기한: ${shortDate(String(a.approval_expires_at))}`); take('approval_expires_at'); }
  if ('teacher_id' in a) { lines.push(`교사: ${a.teacher_id}`); take('teacher_id'); }
  if ('error_code' in a) {
    const code = String(a.error_code);
    lines.push(`오류: ${ERROR_WORD[code] ?? code}`);
    take('error_code');
  }

  // IDs (admin, invite, application) and anything new stay in the original record only.
  const rest = [...Object.keys(b), ...Object.keys(a)].filter((k) => !used.has(k));
  return { lines, hasMore: rest.length > 0 };
}

interface AuditEventLike {
  action: string;
  target_type: string;
  target_id: string;
  admin_uid: string;
  result: string;
  timestamp: string;
}

// Some actions write a "started" event and then a "success"/"failed" event for the same thing.
// Hide a "started" event once its result is on the same page: the result says everything.
// A "started" event without a result stays, since the action may have stopped halfway.
export function hideFinishedStarts<T extends AuditEventLike>(events: T[]): T[] {
  const key = (ev: T) => [ev.action, ev.target_type, ev.target_id, ev.admin_uid].join('\u0000');
  const open = new Map<string, number[]>();
  const hidden = new Set<number>();
  // Oldest first, so each result closes the latest start before it.
  const order = events.map((_, i) => i).sort((a, b) => events[a].timestamp.localeCompare(events[b].timestamp) || b - a);
  for (const i of order) {
    const ev = events[i];
    const k = key(ev);
    if (ev.result === 'started') {
      open.set(k, [...(open.get(k) ?? []), i]);
    } else {
      const starts = open.get(k);
      const start = starts?.pop();
      if (start !== undefined) hidden.add(start);
    }
  }
  return events.filter((_, i) => !hidden.has(i));
}
