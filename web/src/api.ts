import {
  AuditListResponse,
  ErrorResponse,
  GameSubmission,
  HealthResponse,
  Invite,
  InviteIssueResponse,
  InviteListResponse,
  JoinRequest,
  JoinRequestListResponse,
  MembershipLinkCommitRequest,
  MembershipLinkCommitResponse,
  MembershipLinkPreviewRequest,
  MembershipLinkPreviewResponse,
  MembershipLinkSyncRequest,
  MembershipLinkSyncResponse,
  School,
  SchoolAdminAssignment,
  SchoolAdminList,
  SchoolCreateResponse,
  SchoolMemberListResponse,
  SchoolListResponse,
  SessionResponse,
  SchoolApplication,
} from './types';
import { apiErrorText } from './messages';

let currentCsrfToken: string = '';

export function setCsrfToken(token: string) {
  currentCsrfToken = token;
}

export function getCsrfToken(): string {
  return currentCsrfToken;
}

export class ApiError extends Error {
  code: string;
  details?: Record<string, unknown>;
  status: number;

  constructor(status: number, errorData: ErrorResponse) {
    // English developer sentences from the server become a Korean sentence for the screen.
    super(apiErrorText(status, errorData.code, errorData.message));
    this.name = 'ApiError';
    this.status = status;
    this.code = errorData.code || 'UNKNOWN_ERROR';
    this.details = errorData.details;
  }
}

// Requests in flight, so the page can show that a click is being handled.
let pendingRequests = 0;

function setPendingRequests(next: number) {
  pendingRequests = Math.max(0, next);
  window.dispatchEvent(new CustomEvent('admin-requests-pending', { detail: { count: pendingRequests } }));
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  setPendingRequests(pendingRequests + 1);
  try {
    return await sendRequest<T>(path, options);
  } finally {
    setPendingRequests(pendingRequests - 1);
  }
}

async function sendRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers || {});
  headers.set('Accept', 'application/json');

  if (options.body && typeof options.body === 'string') {
    headers.set('Content-Type', 'application/json');
  }

  const method = (options.method || 'GET').toUpperCase();
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method) && currentCsrfToken) {
    headers.set('X-CSRF-Token', currentCsrfToken);
  }

  const response = await fetch(path, {
    ...options,
    headers,
    credentials: 'include', // Ensures __session cookie is sent
  });

  if (!response.ok) {
    let errData: ErrorResponse;
    try {
      errData = await response.json();
    } catch {
      errData = {
        code: `HTTP_${response.status}`,
        message: apiErrorText(response.status, undefined, undefined),
      };
    }
    if (response.status === 401 && currentCsrfToken && path !== '/api/admin/logout') {
      currentCsrfToken = '';
      window.dispatchEvent(new CustomEvent('admin-session-expired', {
        detail: { message: errData.message || '관리자 로그인 세션이 만료되었습니다. 다시 로그인해 주세요.' },
      }));
    }
    throw new ApiError(response.status, errData);
  }

  return response.json() as Promise<T>;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return request<HealthResponse>('/api/health');
}

// Background calls below skip the pending counter so they never show the busy bar.

// Keeps the API server warm while someone is logged in. /api/health needs no
// session, so it never counts as operator activity on the server.
export async function pingServer(): Promise<void> {
  try {
    await fetch('/api/health', { method: 'GET', headers: { Accept: 'application/json' }, cache: 'no-store' });
  } catch {
    // A missed ping only means the next click may be slower.
  }
}

// Tells the server the operator is still working (typing in a form, reading a
// list) when no other request has gone out for a while.
export async function touchAdminSession(): Promise<void> {
  await sendRequest<SessionResponse>('/api/admin/session', { method: 'GET' });
}

export async function createAdminSession(idToken: string): Promise<SessionResponse> {
  const data = await request<SessionResponse>('/api/admin/session', {
    method: 'POST',
    body: JSON.stringify({ id_token: idToken }),
  });
  setCsrfToken(data.csrf_token);
  return data;
}

export async function fetchCurrentSession(): Promise<SessionResponse> {
  const data = await request<SessionResponse>('/api/admin/session', {
    method: 'GET',
  });
  setCsrfToken(data.csrf_token);
  return data;
}

export async function logoutAdminSession(): Promise<void> {
  await request<{ success: boolean }>('/api/admin/logout', {
    method: 'POST',
  });
  setCsrfToken('');
}

// Schools API
export async function fetchSchools(params: {
  query?: string;
  search?: string;
  status?: string;
  page_size?: number;
  cursor?: string;
} = {}): Promise<SchoolListResponse> {
  const qp = new URLSearchParams();
  if (params.query) qp.set('query', params.query);
  if (params.search) qp.set('search', params.search);
  if (params.status) qp.set('status', params.status);
  if (params.page_size) qp.set('page_size', String(params.page_size));
  if (params.cursor) qp.set('cursor', params.cursor);

  const qs = qp.toString();
  return request<SchoolListResponse>(`/api/admin/schools${qs ? `?${qs}` : ''}`);
}

export async function createSchool(data: {
  name: string;
  region: string;
  institution_code?: string;
  request_id?: string;
}): Promise<SchoolCreateResponse> {
  return request<SchoolCreateResponse>('/api/admin/schools', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function updateSchool(
  schoolId: string,
  data: {
    name?: string;
    region?: string;
    institution_code?: string;
    status?: string;
    expected_revision: number;
  }
): Promise<School> {
  return request<School>(`/api/admin/schools/${schoolId}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  });
}

export async function fetchSchoolAdmins(schoolId: string): Promise<SchoolAdminList> {
  return request<SchoolAdminList>(`/api/admin/schools/${encodeURIComponent(schoolId)}/school-admins`);
}

export async function assignSchoolAdmin(schoolId: string, data: { name: string; email: string }): Promise<SchoolAdminAssignment> {
  return request<SchoolAdminAssignment>(`/api/admin/schools/${encodeURIComponent(schoolId)}/school-admins`, {
    method: 'POST', body: JSON.stringify(data),
  });
}

export async function deactivateSchoolAdmin(schoolId: string, adminId: string): Promise<void> {
  await request(`/api/admin/schools/${encodeURIComponent(schoolId)}/school-admins/${encodeURIComponent(adminId)}/deactivate`, {
    method: 'POST', body: '{}',
  });
}

// Invites API
export async function fetchInvitesForSchool(
  schoolId: string,
  params: { page_size?: number; cursor?: string } = {}
): Promise<InviteListResponse> {
  const qp = new URLSearchParams();
  if (params.page_size) qp.set('page_size', String(params.page_size));
  if (params.cursor) qp.set('cursor', params.cursor);
  const qs = qp.toString();
  return request<InviteListResponse>(`/api/admin/schools/${schoolId}/invites${qs ? `?${qs}` : ''}`);
}

export async function issueInvite(
  schoolId: string,
  data: {
    max_uses?: number;
    expires_days?: number;
    memo?: string;
    request_id?: string;
  } = {}
): Promise<InviteIssueResponse> {
  return request<InviteIssueResponse>(`/api/admin/schools/${schoolId}/invites`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function rotateInvite(
  inviteId: string,
  data: {
    expected_revision: number;
    max_uses?: number;
    expires_days?: number;
    memo?: string;
    request_id?: string;
  }
): Promise<InviteIssueResponse> {
  return request<InviteIssueResponse>(`/api/admin/invites/${inviteId}/rotate`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function revokeInvite(
  inviteId: string,
  data: {
    expected_revision: number;
  }
): Promise<Invite> {
  return request<Invite>(`/api/admin/invites/${inviteId}/revoke`, {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

// Join Requests API
export async function fetchJoinRequests(params: {
  school_id?: string;
  status?: string;
  from_date?: string;
  to_date?: string;
  page_size?: number;
  cursor?: string;
} = {}): Promise<JoinRequestListResponse> {
  const qp = new URLSearchParams();
  if (params.school_id) qp.set('school_id', params.school_id);
  if (params.status) qp.set('status', params.status);
  if (params.from_date) qp.set('from_date', params.from_date);
  if (params.to_date) qp.set('to_date', params.to_date);
  if (params.page_size) qp.set('page_size', String(params.page_size));
  if (params.cursor) qp.set('cursor', params.cursor);

  const qs = qp.toString();
  return request<JoinRequestListResponse>(`/api/admin/join-requests${qs ? `?${qs}` : ''}`);
}

export async function getJoinRequest(requestId: string): Promise<JoinRequest> {
  return request<JoinRequest>(`/api/admin/join-requests/${requestId}`);
}

export async function fetchSchoolApplications(status: string): Promise<{ status: string; applications: SchoolApplication[] }> {
  return request(`/api/admin/school-applications?status=${encodeURIComponent(status)}`);
}
export async function approveSchoolApplication(
  id: string,
  expectedRevision: number
): Promise<{ application: SchoolApplication; school_admin: { admin_id?: string; setup_url?: string; setup_email_status?: string } }> {
  return request(`/api/admin/school-applications/${encodeURIComponent(id)}/approve`, {
    method: 'POST',
    body: JSON.stringify({ expected_revision: expectedRevision }),
  });
}
export async function rejectSchoolApplication(
  id: string,
  expectedRevision: number,
  reason?: string
): Promise<{ application: SchoolApplication }> {
  return request(`/api/admin/school-applications/${encodeURIComponent(id)}/reject`, {
    method: 'POST',
    body: JSON.stringify({ expected_revision: expectedRevision, public_reason: reason || undefined }),
  });
}
export async function fetchGameReviews(status: string): Promise<{ status: string; submissions: GameSubmission[] }> {
  return request(`/api/admin/game-reviews?status=${encodeURIComponent(status)}`);
}

export async function getGameReview(id: string): Promise<{ submission: GameSubmission }> {
  return request(`/api/admin/game-reviews/${encodeURIComponent(id)}`);
}

export async function decideGameReview(
  id: string,
  action: 'approve' | 'reject' | 'revoke',
  reason?: string
): Promise<{ submission: GameSubmission }> {
  return request(`/api/admin/game-reviews/${encodeURIComponent(id)}/${action}`, {
    method: 'POST',
    body: JSON.stringify(action === 'approve' ? {} : { reason }),
  });
}

// Audit API
export async function fetchAuditEvents(params: {
  action?: string;
  target_type?: string;
  target_id?: string;
  admin_uid?: string;
  page_size?: number;
  cursor?: string;
} = {}): Promise<AuditListResponse> {
  const qp = new URLSearchParams();
  if (params.action) qp.set('action', params.action);
  if (params.target_type) qp.set('target_type', params.target_type);
  if (params.target_id) qp.set('target_id', params.target_id);
  if (params.admin_uid) qp.set('admin_uid', params.admin_uid);
  if (params.page_size) qp.set('page_size', String(params.page_size));
  if (params.cursor) qp.set('cursor', params.cursor);

  const qs = qp.toString();
  return request<AuditListResponse>(`/api/admin/audit-events${qs ? `?${qs}` : ''}`);
}

// School Memberships API (Stage 4)
export async function fetchSchoolMembers(
  schoolId: string,
  params: {
    state?: string;
    page_size?: number;
    cursor?: string;
  } = {}
): Promise<SchoolMemberListResponse> {
  const qp = new URLSearchParams();
  if (params.state) qp.set('state', params.state);
  if (params.page_size) qp.set('page_size', String(params.page_size));
  if (params.cursor) qp.set('cursor', params.cursor);

  const qs = qp.toString();
  return request<SchoolMemberListResponse>(`/api/admin/schools/${schoolId}/members${qs ? `?${qs}` : ''}`);
}

export async function previewMembershipLink(
  data: MembershipLinkPreviewRequest
): Promise<MembershipLinkPreviewResponse> {
  return request<MembershipLinkPreviewResponse>('/api/admin/membership-links/preview', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function commitMembershipLink(
  data: MembershipLinkCommitRequest
): Promise<MembershipLinkCommitResponse> {
  return request<MembershipLinkCommitResponse>('/api/admin/membership-links/commit', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function syncMembershipLink(
  data: MembershipLinkSyncRequest
): Promise<MembershipLinkSyncResponse> {
  return request<MembershipLinkSyncResponse>('/api/admin/membership-links/sync', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}
