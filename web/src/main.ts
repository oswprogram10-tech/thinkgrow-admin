import {
  ApiError,
  assignSchoolAdmin,
  commitMembershipLink,
  createSchool,
  decideGameReview,
  fetchAuditEvents,
  fetchGameReviews,
  getGameReview,
  fetchCurrentSession,
  fetchHealth,
  fetchInvitesForSchool,
  fetchJoinRequests,
  fetchSchoolApplications,
  approveSchoolApplication,
  rejectSchoolApplication,
  fetchSchoolMembers,
  fetchSchoolAdmins,
  fetchSchools,
  issueInvite,
  logoutAdminSession,
  pingServer,
  previewMembershipLink,
  revokeInvite,
  rotateInvite,
  updateSchool,
  deactivateSchoolAdmin,
  touchAdminSession,
} from './api';
import { createSessionActivity } from './session-activity';
import { onAuthStateChanged } from 'firebase/auth';
import { auth, loginWithEmailAndPassword, logout } from './auth';
import { bindThemeToggle, themeToggleHtml } from './theme';
import {
  AdminProfile,
  AuditEvent,
  GameSubmission,
  HealthResponse,
  Invite,
  JoinRequest,
  MembershipLinkPreviewResponse,
  School,
  SchoolAdmin,
  SchoolMember,
  SchoolApplication,
} from './types';

export function escapeHtml(text: string | null | undefined): string {
  if (!text) return '';
  return String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

interface AppState {
  admin: AdminProfile | null;
  health: HealthResponse | null;
  activeTab: 'home' | 'schools' | 'school_applications' | 'invites' | 'join_requests' | 'game_reviews' | 'audit';
  loading: boolean;
  loginError: string | null;
  infoMessage: string | null;
  errorMessage: string | null;
  reauthMessage: string | null;

  // Schools state
  schools: School[];
  schoolSearch: string;
  schoolStatusFilter: string;

  // Invites state
  selectedSchoolId: string | null;
  invites: Invite[];
  oneTimeSecretCode: { code: string; title: string; expiresAt: string } | null;

  // Join Requests state
  joinRequests: JoinRequest[];
  pendingRequestsCount: number;
  requestStatusFilter: string;
  requestSchoolFilter: string;

  // Game review state (permission games.review)
  gameReviews: GameSubmission[];
  schoolApplications: SchoolApplication[];
  schoolApplicationStatus: string;
  schoolApplicationsLoaded: boolean;
  schoolApplicationSetup: { school: string; url: string; emailed: boolean } | null;
  gameReviewStatus: string;
  gameReviewsLoaded: boolean;

  // Audit state
  auditEvents: AuditEvent[];
  auditActionFilter: string;

  // School Members state (Stage 4)
  selectedMemberSchool: School | null;
  schoolMembers: SchoolMember[];
  schoolMembersTotal: number;
  schoolMembersFilterState: string;
  schoolMembersNextCursor: string | null;
  schoolMembersHasMore: boolean;
  schoolMembersLoading: boolean;
  previewMembershipLinkData: MembershipLinkPreviewResponse | null;
  membershipLinkTeacherIdInput: string;
  isMembershipPreviewLoading: boolean;
  isMembershipCommitLoading: boolean;
  membershipModalError: string | null;
  membershipModalSuccess: string | null;

  // Active modal
  activeModal: string | null;
  modalData: any;
}

const state: AppState = {
  admin: null,
  health: null,
  activeTab: 'home',
  loading: true,
  loginError: null,
  infoMessage: null,
  errorMessage: null,
  reauthMessage: null,

  schools: [],
  schoolSearch: '',
  schoolStatusFilter: '',

  selectedSchoolId: null,
  invites: [],
  oneTimeSecretCode: null,

  joinRequests: [],
  pendingRequestsCount: 0,
  requestStatusFilter: '',
  requestSchoolFilter: '',

  gameReviews: [],
  schoolApplications: [],
  schoolApplicationStatus: 'pending',
  schoolApplicationsLoaded: false,
  schoolApplicationSetup: null,
  gameReviewStatus: 'pending_review',
  gameReviewsLoaded: false,

  auditEvents: [],
  auditActionFilter: '',

  selectedMemberSchool: null,
  schoolMembers: [],
  schoolMembersTotal: 0,
  schoolMembersFilterState: '',
  schoolMembersNextCursor: null,
  schoolMembersHasMore: false,
  schoolMembersLoading: false,
  previewMembershipLinkData: null,
  membershipLinkTeacherIdInput: '',
  isMembershipPreviewLoading: false,
  isMembershipCommitLoading: false,
  membershipModalError: null,
  membershipModalSuccess: null,

  activeModal: null,
  modalData: null,
};

const appContainer = document.getElementById('app') as HTMLElement;

let closeActiveModal: (() => void) | null = null;
let modalKeyListenerAttached = false;

function waitForRestoredAdminAuth(): Promise<boolean> {
  return new Promise((resolve) => {
    let unsubscribe: (() => void) | null = null;
    let settled = false;
    const finish = (hasUser: boolean) => {
      if (settled) return;
      settled = true;
      unsubscribe?.();
      resolve(hasUser);
    };
    unsubscribe = onAuthStateChanged(auth, (user) => finish(!!user), () => finish(false));
    if (settled) unsubscribe();
  });
}

async function init() {
  state.loading = true;
  render();
  const hadRestoredAuth = waitForRestoredAdminAuth();

  try {
    state.health = await fetchHealth();
  } catch (err) {
    console.error('Failed to fetch health status:', err);
  }

  try {
    const sessionRes = await fetchCurrentSession();
    state.admin = sessionRes.admin;
    state.loginError = null;
    await refreshData();
  } catch (err) {
    state.admin = null;
    if (await hadRestoredAuth && err instanceof ApiError && err.status === 401) {
      state.reauthMessage = '관리자 로그인 세션이 만료되었습니다. 다시 로그인해 주세요.';
    }
  } finally {
    state.loading = false;
    render();
  }
}

async function refreshData() {
  if (!state.admin) return;

  try {
    // The lists do not depend on each other, so they load at the same time.
    // Only the invite list waits when no school is selected yet.
    const invitesSchoolId = state.selectedSchoolId;
    const [schoolRes, reqRes, audRes, invRes] = await Promise.all([
      fetchSchools({
        search: state.schoolSearch,
        status: state.schoolStatusFilter || undefined,
      }),
      fetchJoinRequests({
        school_id: state.requestSchoolFilter || undefined,
        status: state.requestStatusFilter || undefined,
      }),
      state.activeTab === 'audit'
        ? fetchAuditEvents({ action: state.auditActionFilter || undefined })
        : Promise.resolve(null),
      invitesSchoolId ? fetchInvitesForSchool(invitesSchoolId) : Promise.resolve(null),
    ]);

    state.schools = schoolRes.schools;
    state.joinRequests = reqRes.requests;
    state.pendingRequestsCount = reqRes.pending_count;
    if (audRes) state.auditEvents = audRes.events;
    if (state.activeTab === 'school_applications' && canReadSchools()) {
      state.schoolApplications = (await fetchSchoolApplications(state.schoolApplicationStatus)).applications;
      state.schoolApplicationsLoaded = true;
    }
    if (state.activeTab === 'game_reviews' && canReviewGames()) {
      state.gameReviews = (await fetchGameReviews(state.gameReviewStatus)).submissions;
      state.gameReviewsLoaded = true;
    }

    if (!state.selectedSchoolId && state.schools.length > 0) {
      state.selectedSchoolId = state.schools[0].school_id;
    }
    if (state.selectedSchoolId && state.selectedSchoolId === invitesSchoolId && invRes) {
      state.invites = invRes.invites;
    } else if (state.selectedSchoolId) {
      state.invites = (await fetchInvitesForSchool(state.selectedSchoolId)).invites;
    }
  } catch (err: any) {
    console.error('Data refresh error:', err);
    state.errorMessage = err.message || '데이터를 불러오는 중 오류가 발생했습니다.';
  }
}

// True while the user is typing or has a dialog open, so a background
// refresh must not redraw the page under them.
function userIsEditing(): boolean {
  const active = document.activeElement;
  if (active && appContainer.contains(active) && active.matches('input, textarea, select')) return true;
  return !!appContainer.querySelector('.modal-backdrop, dialog[open]');
}

// Switch views at once with the data already on screen, then refresh.
async function showTab(tab: AppState['activeTab']) {
  state.activeTab = tab;
  state.errorMessage = null;
  // The audit list is only fetched on its own tab; with nothing loaded yet an
  // instant render would show a misleading empty list, so wait for it.
  if ((tab === 'audit' && state.auditEvents.length === 0) || (tab === 'game_reviews' && !state.gameReviewsLoaded) || (tab === 'school_applications' && !state.schoolApplicationsLoaded)) {
    await refreshData();
    render();
    return;
  }
  render();
  await refreshData();
  if (state.activeTab === tab && (!userIsEditing() || state.errorMessage)) render();
}

let busyTimer: number | undefined;
const IDLE_LOGOUT_MESSAGE = '15분 동안 조작이 없어 자동으로 로그아웃했습니다. 다시 로그인해 주세요.';

// While logged in: log out after 15 minutes without input, and ping the
// server every few minutes so a click after a long pause skips a cold start.
const sessionActivity = createSessionActivity({
  pingServer,
  touchServer: touchAdminSession,
  onIdle: async () => {
    try {
      await logoutAdminSession();
      await logout();
    } catch (err) {
      console.error('Idle logout error:', err);
    }
    state.admin = null;
    state.loginError = null;
    state.infoMessage = null;
    state.errorMessage = null;
    state.reauthMessage = IDLE_LOGOUT_MESSAGE;
    state.activeModal = null;
    state.modalData = null;
    render();
  },
});

function syncSessionActivity() {
  if (state.admin && !sessionActivity.running()) sessionActivity.start();
  else if (!state.admin && sessionActivity.running()) sessionActivity.stop();
}

window.addEventListener('admin-requests-pending', (event: Event) => {
  const count = (event as CustomEvent<{ count: number }>).detail.count;
  if (count > 0) sessionActivity.noteServerRequest();
  window.clearTimeout(busyTimer);
  if (count > 0) {
    // Short requests finish before the bar would flash.
    busyTimer = window.setTimeout(() => document.body.classList.add('is-busy'), 120);
  } else {
    document.body.classList.remove('is-busy');
  }
});

function render() {
  syncSessionActivity();
  if (state.loading) {
    appContainer.innerHTML = `
      <div class="loading-screen">
        <div class="spinner"></div>
        <p>생각쑥쑥 관리자 시스템을 준비하는 중입니다...</p>
      </div>
    `;
    return;
  }

  if (!state.admin) {
    renderLogin();
  } else {
    renderDashboard();
  }
  attachNoticeDialogEvents();
}

function renderNoticeDialog(): string {
  const message = state.reauthMessage || state.errorMessage;
  if (!message) return '';
  const isReauth = !!state.reauthMessage;
  return `
    <dialog id="notice-dialog" class="notice-dialog" aria-labelledby="notice-dialog-title" aria-describedby="notice-dialog-message">
      <div class="modal-header">
        <h3 id="notice-dialog-title">${isReauth ? '로그인이 필요합니다' : '확인이 필요합니다'}</h3>
      </div>
      <div class="modal-body"><p id="notice-dialog-message">${escapeHtml(message)}</p></div>
      <div class="modal-footer"><button type="button" id="notice-dialog-close" class="btn btn-primary">${isReauth ? '확인하고 로그인' : '확인'}</button></div>
    </dialog>
  `;
}

function attachNoticeDialogEvents() {
  const dialog = document.getElementById('notice-dialog') as HTMLDialogElement | null;
  if (!dialog) return;
  const closeButton = document.getElementById('notice-dialog-close') as HTMLButtonElement | null;
  const dismiss = () => {
    if (dialog.open) dialog.close();
    state.reauthMessage = null;
    state.errorMessage = null;
    render();
    if (!state.admin) (document.getElementById('email') as HTMLInputElement | null)?.focus();
  };
  closeButton?.addEventListener('click', dismiss);
  dialog.addEventListener('cancel', (event) => {
    event.preventDefault();
    dismiss();
  });
  if (!dialog.open) {
    dialog.showModal();
    closeButton?.focus();
  }
}

function renderLogin() {
  const alertHtml = state.loginError
    ? `<div class="alert alert-danger">${escapeHtml(state.loginError)}</div>`
    : state.infoMessage
    ? `<div class="alert alert-info">${escapeHtml(state.infoMessage)}</div>`
    : '';

  const envBadge = state.health
    ? `<span class="badge badge-info">${escapeHtml(state.health.app_env)}</span>`
    : '';

  appContainer.innerHTML = `
    <div class="auth-shell">
      <div class="auth-topbar">
        <span class="auth-brand">생각쑥쑥 관리자</span>
        ${themeToggleHtml()}
      </div>
      <div class="auth-container">
        <div class="auth-card">
          <div class="auth-header">
            <h1>생각쑥쑥 관리자 로그인 ${envBadge}</h1>
            <p>학교 및 가입 초대 코드 관리 전용 시스템 (2단계)</p>
          </div>
          ${alertHtml}
          <form id="login-form" class="auth-form">
            <div class="form-group">
              <label for="email">관리자 이메일</label>
              <input type="email" id="email" required placeholder="admin@thinkgrow.app" autofocus autocomplete="username" />
            </div>
            <div class="form-group">
              <label for="password">비밀번호</label>
              <input type="password" id="password" required placeholder="비밀번호를 입력하세요" autocomplete="current-password" />
            </div>
            <button type="submit" id="submit-btn" class="btn btn-primary">
              관리자 로그인
            </button>
          </form>
          <p><a href="https://schoolclassscorecheck.web.app/email-verification.html" target="_blank" rel="noopener noreferrer">이메일 인증 메일 보내기 / 재전송</a></p>
          <p>이메일 인증은 관리자 권한 등록 전에도 진행할 수 있습니다. 새 창에서 본인 계정을 확인하며, 관리자 권한은 운영자가 별도로 등록합니다.</p>
        </div>
      </div>
    </div>
    ${renderNoticeDialog()}
  `;

  bindThemeToggle();

  const form = document.getElementById('login-form') as HTMLFormElement;
  const submitBtn = document.getElementById('submit-btn') as HTMLButtonElement;

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const emailInput = document.getElementById('email') as HTMLInputElement;
    const passInput = document.getElementById('password') as HTMLInputElement;

    submitBtn.disabled = true;
    submitBtn.textContent = '인증 확인 중...';
    state.loginError = null;
    state.infoMessage = null;

    try {
      const res = await loginWithEmailAndPassword(emailInput.value.trim(), passInput.value);
      state.admin = res.admin;
      state.loginError = null;
      state.reauthMessage = null;
      state.errorMessage = null;
      await refreshData();
      render();
    } catch (err: any) {
      console.error('Login error:', err);
      let errorMsg = '로그인에 실패했습니다. 관리자 정보를 확인해 주세요.';
      if (err.code === 'ADMIN_NOT_ACTIVE') {
        errorMsg = '등록된 관리자 명부에 존재하지 않거나 비활성화된 계정입니다. 교사/학생 계정은 관리자 로그인이 불가합니다.';
      } else if (err.code === 'ORIGIN_MISMATCH') {
        errorMsg = '허용되지 않은 도메인(Origin)에서의 요청입니다.';
      } else if (err.message) {
        errorMsg = err.message;
      }
      state.loginError = errorMsg;
      render();
    }
  });
}

function renderDashboard() {
  if (!state.admin) return;

  const envBadge = state.health
    ? `<span class="badge badge-info">${escapeHtml(state.health.app_env)}</span>`
    : '';

  const safeEmail = escapeHtml(state.admin.email);
  const safeUidPrefix = escapeHtml(state.admin.uid.slice(0, 8));

  const alertHtml = state.infoMessage
    ? `<div class="alert alert-info" style="margin-bottom: 20px;">
        ${escapeHtml(state.infoMessage)}
        <button class="btn btn-sm btn-secondary" style="margin-left: 10px;" id="clear-info-btn">닫기</button>
      </div>`
    : '';

  const pendingBadge = state.pendingRequestsCount > 0
    ? `<span class="badge-count">${state.pendingRequestsCount}</span>`
    : '';

  appContainer.innerHTML = `
    <header class="navbar">
      <div class="nav-brand">
        <h2>생각쑥쑥 관리자 콘솔</h2>
        ${envBadge}
        <span class="badge badge-active">2단계 완성 (학교·초대코드·가입심사)</span>
      </div>
      <div class="nav-user">
        <div class="user-info">
          <div class="user-email">${safeEmail}</div>
          <div class="user-role">UID: ${safeUidPrefix}...</div>
        </div>
        ${themeToggleHtml()}
        <button id="logout-btn" class="btn btn-secondary">로그아웃</button>
      </div>
    </header>

    <main class="dashboard-main">
      ${alertHtml}
      <nav class="tab-nav" role="tablist" aria-label="관리자 화면">
        <button class="tab-btn ${state.activeTab === 'home' ? 'active' : ''}" data-tab="home" role="tab" aria-selected="${state.activeTab === 'home'}">
          관리 홈
        </button>
        <button class="tab-btn ${state.activeTab === 'schools' ? 'active' : ''}" data-tab="schools" role="tab" aria-selected="${state.activeTab === 'schools'}">
          학교 관리
        </button>
        ${canReadSchools() ? `<button class="tab-btn ${state.activeTab === 'school_applications' ? 'active' : ''}" data-tab="school_applications" role="tab" aria-selected="${state.activeTab === 'school_applications'}">
          학교 신청
        </button>` : ''}
        <button class="tab-btn ${state.activeTab === 'invites' ? 'active' : ''}" data-tab="invites" role="tab" aria-selected="${state.activeTab === 'invites'}">
          초대 코드 관리
        </button>
        <button class="tab-btn ${state.activeTab === 'join_requests' ? 'active' : ''}" data-tab="join_requests" role="tab" aria-selected="${state.activeTab === 'join_requests'}">
          가입 요청함 ${pendingBadge}
        </button>
        ${canReviewGames() ? `<button class="tab-btn ${state.activeTab === 'game_reviews' ? 'active' : ''}" data-tab="game_reviews" role="tab" aria-selected="${state.activeTab === 'game_reviews'}">
          게임 검토
        </button>` : ''}
        <button class="tab-btn ${state.activeTab === 'audit' ? 'active' : ''}" data-tab="audit" role="tab" aria-selected="${state.activeTab === 'audit'}">
          감사 이력
        </button>
      </nav>

      <div id="tab-content" role="tabpanel">
        ${renderTabContent()}
      </div>
    </main>

    ${renderModalContent()}
    ${renderNoticeDialog()}
  `;

  attachDashboardEvents();
  bindThemeToggle();
}

function renderTabContent(): string {
  switch (state.activeTab) {
    case 'home':
      return renderHomeTab();
    case 'schools':
      return renderSchoolsTab();
    case 'invites':
      return renderInvitesTab();
    case 'school_applications':
      return renderSchoolApplicationsTab();
    case 'join_requests':
      return renderJoinRequestsTab();
    case 'game_reviews':
      return renderGameReviewsTab();
    case 'audit':
      return renderAuditTab();
    default:
      return '';
  }
}

function renderHomeTab(): string {
  const permPills = (state.admin?.permissions || [])
    .map((p) => `<span class="permission-pill">${escapeHtml(p)}</span>`)
    .join('');

  return `
    <div class="card-grid">
      <div class="card">
        <h3>관리자 계정 상태</h3>
        <p>인증 계정: <strong>${escapeHtml(state.admin?.email)}</strong></p>
        <p>식별자(UID): <code>${escapeHtml(state.admin?.uid)}</code></p>
        <div style="margin-top: 10px;">
          <small style="color: var(--text-muted); font-weight: 600;">보유 관리 권한:</small>
          <div class="permission-list">${permPills}</div>
        </div>
      </div>

      <div class="card">
        <h3>가입 심사 현황</h3>
        <p style="font-size: 1.8rem; font-weight: 700; color: ${state.pendingRequestsCount > 0 ? 'var(--tg-danger)' : 'var(--tg-accent-text)'}; margin: 10px 0;">
          ${state.pendingRequestsCount} <span style="font-size: 1rem; font-weight: normal; color: var(--text-muted);">건 대기 중</span>
        </p>
        <button class="btn btn-primary btn-sm" id="btn-go-requests">가입 요청함 바로가기</button>
      </div>

      <div class="card">
        <h3>등록된 학교</h3>
        <p style="font-size: 1.8rem; font-weight: 700; color: var(--tg-accent-text); margin: 10px 0;">
          ${state.schools.length} <span style="font-size: 1rem; font-weight: normal; color: var(--text-muted);">개 학교</span>
        </p>
        <button class="btn btn-secondary btn-sm" id="btn-go-schools">학교 목록 보기</button>
      </div>
    </div>

    <div class="card" style="margin-top: 16px;">
      <h3>2단계 구현 상태 요약</h3>
      <ul style="padding-left: 20px; font-size: 0.9rem; color: var(--text-muted); line-height: 1.8;">
        <li><strong>학교 등록 및 수정 (AT03, AT14):</strong> 학교별 독립 관리 및 버전 충돌(revision) 감지.</li>
        <li><strong>초대 코드 발급 및 회전 (AT04, AT05):</strong> 원문 1회 발급/단방향 SHA-256 해시 저장/누출 방지.</li>
        <li><strong>교사 가입 심사 및 정원 예약 (AT06, AT19):</strong> 승인 시 원자적 좌석 예약, 잔여 0석 시 즉각 충돌 차단.</li>
        <li><strong>감사 이력 로그 (AT05):</strong> 비밀번호·원문 토큰 제외 안전한 변경 감사 추적.</li>
      </ul>
    </div>
  `;
}

function renderSchoolsTab(): string {
  const rows = state.schools.map((school) => {
    let statusBadge = `<span class="badge badge-active">정상 운영</span>`;
    if (school.status === 'enrollment_closed') {
      statusBadge = `<span class="badge badge-closed">가입 일시 중단</span>`;
    } else if (school.status === 'archived') {
      statusBadge = `<span class="badge badge-archived">보관됨</span>`;
    }

    return `
      <tr>
        <td><strong>${escapeHtml(school.name)}</strong><br/><small style="color: var(--text-muted); font-family: monospace;">${escapeHtml(school.school_id)}</small></td>
        <td>${escapeHtml(school.region)}</td>
        <td>${escapeHtml(school.institution_code || '-')}</td>
        <td>${statusBadge}</td>
        <td>rev ${school.revision}</td>
        <td><small>${escapeHtml(school.created_at.slice(0, 10))}</small></td>
        <td>
          <button class="btn btn-secondary btn-sm btn-edit-school" data-id="${escapeHtml(school.school_id)}">수정</button>
          <button class="btn btn-primary btn-sm btn-school-invites" data-id="${escapeHtml(school.school_id)}">초대 코드</button>
          <button class="btn btn-secondary btn-sm btn-school-members" data-id="${escapeHtml(school.school_id)}">소속 교사</button>
          ${state.admin?.permissions.includes('schools.write') ? `<button class="btn btn-secondary btn-sm btn-school-admins" data-id="${escapeHtml(school.school_id)}">학교 관리자</button>` : ''}
        </td>
      </tr>
    `;
  }).join('');

  return `
    <div class="action-bar">
      <div class="filter-group">
        <input type="text" id="school-search-input" class="search-input" placeholder="학교명, 지역 검색..." value="${escapeHtml(state.schoolSearch)}" />
        <select id="school-status-select" class="select-input">
          <option value="">전체 상태</option>
          <option value="active" ${state.schoolStatusFilter === 'active' ? 'selected' : ''}>정상 운영</option>
          <option value="enrollment_closed" ${state.schoolStatusFilter === 'enrollment_closed' ? 'selected' : ''}>가입 일시 중단</option>
          <option value="archived" ${state.schoolStatusFilter === 'archived' ? 'selected' : ''}>보관됨</option>
        </select>
        <button class="btn btn-secondary btn-sm" id="btn-school-search">검색</button>
      </div>
      <button class="btn btn-primary btn-sm" id="btn-open-create-school">+ 새 학교 등록</button>
    </div>

    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr>
            <th>학교명 / ID</th>
            <th>지역 / 관할</th>
            <th>기관 코드</th>
            <th>가입 상태</th>
            <th>버전</th>
            <th>등록일</th>
            <th>작업</th>
          </tr>
        </thead>
        <tbody>
          ${rows.length > 0 ? rows : `<tr><td colspan="7" class="empty-state">등록된 학교가 없습니다.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;
}

function renderInvitesTab(): string {
  const schoolOptions = state.schools.map((s) => {
    return `<option value="${escapeHtml(s.school_id)}" ${s.school_id === state.selectedSchoolId ? 'selected' : ''}>
      ${escapeHtml(s.name)} (${escapeHtml(s.region)})
    </option>`;
  }).join('');

  const selectedSchool = state.schools.find((s) => s.school_id === state.selectedSchoolId);

  const inviteRows = state.invites.map((inv) => {
    const isRevoked = inv.status === 'revoked';
    const statusBadge = isRevoked
      ? `<span class="badge badge-revoked">폐기됨</span>`
      : `<span class="badge badge-active">사용 가능</span>`;

    const remaining = Math.max(0, inv.max_uses - (inv.successful_uses + inv.reserved_uses));

    return `
      <tr>
        <td><strong>제${inv.generation}세대</strong><br/><small style="font-family: monospace;">${escapeHtml(inv.invite_id)}</small></td>
        <td>${statusBadge}</td>
        <td>
          <strong>${inv.successful_uses + inv.reserved_uses} / ${inv.max_uses}</strong>
          <br/><small style="color: var(--text-muted);">(예약: ${inv.reserved_uses}석, 완료: ${inv.successful_uses}석, 잔여: ${remaining}석)</small>
        </td>
        <td><small>${escapeHtml(inv.expires_at.slice(0, 10))}</small></td>
        <td>${escapeHtml(inv.memo || '-')}</td>
        <td>
          ${!isRevoked ? `
            <button class="btn btn-secondary btn-sm btn-rotate-invite" data-id="${escapeHtml(inv.invite_id)}" data-rev="${inv.revision}">코드 회전</button>
            <button class="btn btn-danger btn-sm btn-revoke-invite" data-id="${escapeHtml(inv.invite_id)}" data-rev="${inv.revision}">폐기</button>
          ` : '<span style="color: var(--text-muted); font-size: 0.8rem;">종료됨</span>'}
        </td>
      </tr>
    `;
  }).join('');

  return `
    <div class="action-bar">
      <div class="filter-group">
        <label style="font-weight: 600; font-size: 0.875rem;">대상 학교 선택:</label>
        <select id="invite-school-select" class="select-input">
          ${schoolOptions.length > 0 ? schoolOptions : '<option value="">학교를 먼저 등록하세요</option>'}
        </select>
      </div>
      ${selectedSchool && selectedSchool.status !== 'archived' ? `
        <button class="btn btn-primary btn-sm" id="btn-open-issue-invite">+ 새 초대 코드 발급</button>
      ` : ''}
    </div>

    ${state.oneTimeSecretCode ? `
      <div class="alert alert-warning" style="margin-top: 10px;">
        <h4 style="font-size: 1rem; font-weight: 700; margin-bottom: 6px;">⚠️ ${escapeHtml(state.oneTimeSecretCode.title)}</h4>
        <p style="font-size: 0.875rem;">이 원문 코드는 보안 원칙(AT05)에 따라 <strong>지금 단 한 번만</strong> 표시됩니다. 서버와 DB에는 단방향 해시만 저장되므로 창을 닫으면 다시 조회할 수 없습니다. 즉시 복사하여 교사에게 안전하게 전달하세요.</p>
        <div class="code-display-box">
          <span id="secret-code-text">${escapeHtml(state.oneTimeSecretCode.code)}</span>
          <button class="btn btn-secondary btn-sm" id="btn-copy-code">코드 복사</button>
        </div>
        <button class="btn btn-sm btn-secondary" id="btn-dismiss-code">확인 완료 (창 닫기)</button>
      </div>
    ` : ''}

    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr>
            <th>코드 세대 / ID</th>
            <th>상태</th>
            <th>정원 / 사용량</th>
            <th>만료일</th>
            <th>관리자 메모</th>
            <th>작업</th>
          </tr>
        </thead>
        <tbody>
          ${inviteRows.length > 0 ? inviteRows : `<tr><td colspan="6" class="empty-state">해당 학교에 발급된 초대 코드가 없습니다.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;
}

function renderJoinRequestsTab(): string {
  const schoolOptions = state.schools.map((s) => {
    return `<option value="${escapeHtml(s.school_id)}" ${s.school_id === state.requestSchoolFilter ? 'selected' : ''}>
      ${escapeHtml(s.name)}
    </option>`;
  }).join('');

  const rows = state.joinRequests.map((req) => {
    let statusBadge = `<span class="badge badge-pending">대기 중</span>`;
    if (req.status === 'approved') statusBadge = `<span class="badge badge-approved">승인됨</span>`;
    else if (req.status === 'rejected') statusBadge = `<span class="badge badge-rejected">반려됨</span>`;
    else if (req.status === 'revoked') statusBadge = `<span class="badge badge-revoked">승인 취소</span>`;
    else if (req.status === 'completing') statusBadge = `<span class="badge badge-info">계정 생성 중</span>`;
    else if (req.status === 'completed') statusBadge = `<span class="badge badge-active">가입 완료</span>`;

    return `
      <tr>
        <td><strong>${escapeHtml(req.name)}</strong></td>
        <td>${escapeHtml(req.email)}</td>
        <td>${escapeHtml(req.school_name || req.school_id)}</td>
        <td>${statusBadge}</td>
        <td>제${req.invite_generation}세대</td>
        <td><small>${escapeHtml(req.created_at.slice(0, 16).replace('T', ' '))}</small></td>
        <td>
          <button class="btn btn-primary btn-sm btn-review-request" data-id="${escapeHtml(req.request_id)}">
            상세보기
          </button>
        </td>
      </tr>
    `;
  }).join('');

  return `
    <div class="action-bar">
      <div class="filter-group">
        <select id="req-school-select" class="select-input">
          <option value="">모든 학교</option>
          ${schoolOptions}
        </select>
        <select id="req-status-select" class="select-input">
          <option value="">전체 상태</option>
          <option value="pending" ${state.requestStatusFilter === 'pending' ? 'selected' : ''}>심사 대기 (${state.pendingRequestsCount})</option>
          <option value="approved" ${state.requestStatusFilter === 'approved' ? 'selected' : ''}>승인됨</option>
          <option value="rejected" ${state.requestStatusFilter === 'rejected' ? 'selected' : ''}>반려됨</option>
          <option value="revoked" ${state.requestStatusFilter === 'revoked' ? 'selected' : ''}>승인 취소됨</option>
          <option value="completed" ${state.requestStatusFilter === 'completed' ? 'selected' : ''}>가입 완료</option>
        </select>
        <button class="btn btn-secondary btn-sm" id="btn-filter-requests">필터 적용</button>
      </div>
    </div>

    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr>
            <th>신청 교사명</th>
            <th>이메일</th>
            <th>신청 학교</th>
            <th>상태</th>
            <th>사용 코드</th>
            <th>신청 일시</th>
            <th>심사</th>
          </tr>
        </thead>
        <tbody>
          ${rows.length > 0 ? rows : `<tr><td colspan="7" class="empty-state">해당 조건의 가입 신청이 없습니다.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;
}

function canReadSchools(): boolean {
  return !!state.admin?.permissions.includes('schools.read');
}

function canWriteSchools(): boolean {
  return !!state.admin?.permissions.includes('schools.write');
}

const SCHOOL_APPLICATION_LABELS: Record<string, [string, string]> = {
  pending: ['검토 대기', 'badge-pending'],
  approved: ['승인됨', 'badge-approved'],
  rejected: ['반려됨', 'badge-rejected'],
};

function renderSchoolApplicationsTab(): string {
  const canWrite = canWriteSchools();
  const rows = state.schoolApplications.map((app) => {
    const [label, cls] = SCHOOL_APPLICATION_LABELS[app.status] || [app.status, 'badge-info'];
    const pending = app.status === 'pending' && canWrite;
    const reasonId = `school-app-reason-${escapeHtml(app.application_id)}`;
    return `
      <tr>
        <td><strong>${escapeHtml(app.school_name)}</strong><br /><small>${escapeHtml(app.region)}${app.institution_code ? ` · ${escapeHtml(app.institution_code)}` : ''}</small></td>
        <td>${escapeHtml(app.applicant_name)}<br /><small>${escapeHtml(app.applicant_email)}</small></td>
        <td><span class="badge ${cls}">${escapeHtml(label)}</span>${app.school_id && app.status === 'pending' ? '<br /><small>학교 생성됨 · 관리자 발급 재시도 필요</small>' : ''}${app.public_reason ? `<br /><small>사유: ${escapeHtml(app.public_reason)}</small>` : ''}</td>
        <td><small>${escapeHtml((app.created_at || '').slice(0, 16).replace('T', ' '))}</small></td>
        <td>
          ${pending ? `
            <button class="btn btn-primary btn-sm btn-school-app-approve" data-id="${escapeHtml(app.application_id)}">승인</button>
            ${app.school_id ? '' : `
              <input type="text" id="${reasonId}" class="search-input" maxlength="500" placeholder="반려 사유(선택)" aria-label="반려 사유" style="margin-top: 6px;" />
              <button class="btn btn-danger btn-sm btn-school-app-reject" data-id="${escapeHtml(app.application_id)}" style="margin-top: 6px;">반려</button>`}
          ` : ''}
        </td>
      </tr>`;
  }).join('');
  const option = (value: string, label: string) =>
    `<option value="${value}" ${state.schoolApplicationStatus === value ? 'selected' : ''}>${label}</option>`;
  const setup = state.schoolApplicationSetup;
  return `
    <div class="action-bar">
      <div class="filter-group">
        <select id="school-app-status" class="select-input" aria-label="신청 상태">
          ${option('pending', '검토 대기')}
          ${option('approved', '승인됨')}
          ${option('rejected', '반려됨')}
        </select>
        <button class="btn btn-secondary btn-sm" id="btn-filter-school-apps">불러오기</button>
      </div>
    </div>
    <p style="font-size: 0.85rem; color: var(--text-muted); margin-bottom: 12px;">
      학교가 신청한 이용 신청입니다. 승인하면 학교를 만들고 신청자를 학교 관리자로 지정합니다. 학교 관리자는 교사 가입을 직접 승인합니다. 학교 삭제는 학교 관리 탭에서 상태를 "보관됨"으로 바꾸면 됩니다.
    </p>
    ${setup ? `
      <div class="alert alert-info" role="status" style="margin-bottom: 12px;">
        <p>${escapeHtml(setup.school)} 학교 관리자 비밀번호 설정 링크입니다. ${setup.emailed
          ? '신청자에게 설정 메일을 보냈습니다. 메일이 오지 않았다고 하면 이 링크를 안전하게 전달해 주세요.'
          : '설정 메일을 보내지 못했으니 신청자에게 안전하게 전달해 주세요.'} 화면을 벗어나면 다시 볼 수 없습니다.</p>
        <textarea id="school-app-setup-url" readonly rows="3" style="width: 100%;">${escapeHtml(setup.url)}</textarea>
      </div>` : ''}
    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr><th>학교</th><th>신청자(학교 관리자)</th><th>상태</th><th>신청 일시</th><th>처리</th></tr>
        </thead>
        <tbody>
          ${rows || `<tr><td colspan="5" class="empty-state">해당 상태의 학교 신청이 없습니다.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;
}

function canReviewGames(): boolean {
  return !!state.admin?.permissions.includes('games.review');
}

const GAME_STATUS_LABELS: Record<string, [string, string]> = {
  pending_review: ['검토 대기', 'badge-pending'],
  approved: ['승인됨', 'badge-approved'],
  rejected: ['거절됨', 'badge-rejected'],
  revoked: ['승인 철회', 'badge-revoked'],
};

function gameStatusBadge(status: string): string {
  const [label, cls] = GAME_STATUS_LABELS[status] || [status, 'badge-info'];
  return `<span class="badge ${cls}">${escapeHtml(label)}</span>`;
}

function gameCompatText(game: GameSubmission): string {
  const local = game.local_compat;
  if (!local) return '설치판 호환 확인 전';
  if (local.compatible) return '설치판 호환';
  return `설치판 설치 불가${local.reasons?.[0] ? ` (${local.reasons[0]})` : ''}`;
}

function formatBytes(value: number | null): string {
  if (!value) return '-';
  if (value < 1024 * 1024) return `${Math.max(1, Math.round(value / 1024))}KB`;
  return `${(value / 1024 / 1024).toFixed(1)}MB`;
}

function gameVisibilityText(game: GameSubmission): string {
  return game.visibility === 'public' ? '마켓 공개' : '비공개';
}

function renderGameReviewsTab(): string {
  const rows = state.gameReviews.map((game) => `
      <tr>
        <td><strong>${escapeHtml(game.title)}</strong><br /><small>${escapeHtml(game.category)}</small></td>
        <td>${escapeHtml(game.version)}</td>
        <td>${gameStatusBadge(game.status)}</td>
        <td>${escapeHtml(gameVisibilityText(game))}</td>
        <td><small>${escapeHtml(gameCompatText(game))}</small></td>
        <td><small>${escapeHtml((game.created_at || '').slice(0, 16).replace('T', ' '))}</small></td>
        <td>
          <button class="btn btn-primary btn-sm btn-review-game" data-id="${escapeHtml(game.id)}">
            ${game.status === 'pending_review' ? '검토하기' : '상세보기'}
          </button>
        </td>
      </tr>`).join('');
  const option = (value: string, label: string) =>
    `<option value="${value}" ${state.gameReviewStatus === value ? 'selected' : ''}>${label}</option>`;
  return `
    <div class="action-bar">
      <div class="filter-group">
        <select id="game-review-status" class="select-input" aria-label="검토 상태">
          ${option('pending_review', '검토 대기')}
          ${option('approved', '승인됨')}
          ${option('rejected', '거절됨')}
        </select>
        <button class="btn btn-secondary btn-sm" id="btn-filter-game-reviews">불러오기</button>
      </div>
    </div>
    <p style="font-size: 0.85rem; color: var(--text-muted); margin-bottom: 12px;">
      교사가 온라인에 제출한 정적 게임입니다. "마켓 공개"로 제출된 게임은 승인하면 바로 마켓플레이스에 게시됩니다.
    </p>
    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr><th>게임</th><th>버전</th><th>상태</th><th>공개 범위</th><th>설치판 호환</th><th>제출 일시</th><th>검토</th></tr>
        </thead>
        <tbody>
          ${rows || `<tr><td colspan="7" class="empty-state">해당 상태의 게임 제출물이 없습니다.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;
}

function renderGameReviewModal(game: GameSubmission): string {
  const pkg = game.package;
  const files = (pkg?.files || []).slice(0, 50).map((file) => {
    const path = typeof file === 'string' ? file : file.path || '';
    const bytes = typeof file === 'string' ? null : file.bytes ?? null;
    return `<li><code>${escapeHtml(path)}</code>${bytes != null ? ` <small>(${escapeHtml(formatBytes(bytes))})</small>` : ''}</li>`;
  }).join('');
  const isPending = game.status === 'pending_review' && game.can_review;
  const isApproved = game.status === 'approved';
  return `
    <div class="modal-backdrop">
      <div class="modal-dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title">
        <div class="modal-header">
          <h3 id="modal-title">게임 제출물 검토</h3>
          <button class="modal-close" id="modal-close-btn">&times;</button>
        </div>
        <div class="modal-body">
          <div style="background: var(--tg-surface-2); padding: 14px; border-radius: var(--radius); font-size: 0.875rem; display: flex; flex-direction: column; gap: 6px;">
            <div>게임: <strong>${escapeHtml(game.title)}</strong> (버전 ${escapeHtml(game.version)})</div>
            <div>분류: ${escapeHtml(game.category || '-')}</div>
            <div>설명: ${escapeHtml(game.description || '-')}</div>
            <div>상태: ${gameStatusBadge(game.status)} · 공개 범위: ${escapeHtml(gameVisibilityText(game))}</div>
            <div>크기: ${escapeHtml(formatBytes(game.package_bytes))} · 파일 ${escapeHtml(String(game.file_count ?? '-'))}개 · 시작 파일 <code>${escapeHtml(game.entry_file || '-')}</code></div>
            <div>설치판 호환: ${escapeHtml(gameCompatText(game))}</div>
            <div>패키지 SHA-256: <code style="word-break: break-all;">${escapeHtml(game.package_hash || '-')}</code></div>
            ${game.rejection_reason ? `<div>거절 사유: ${escapeHtml(game.rejection_reason)}</div>` : ''}
            ${game.revoke_reason ? `<div>철회 사유: ${escapeHtml(game.revoke_reason)}</div>` : ''}
          </div>
          ${files ? `<h4 style="font-size: 0.95rem; font-weight: 700; margin: 12px 0 6px;">파일 목록${pkg?.files_truncated ? ' (일부)' : ''}</h4><ul style="font-size: 0.8rem; max-height: 160px; overflow: auto;">${files}</ul>` : ''}
          ${pkg?.entry_preview ? `<h4 style="font-size: 0.95rem; font-weight: 700; margin: 12px 0 6px;">시작 파일 미리보기${pkg.entry_preview_truncated ? ' (앞부분)' : ''}</h4><pre style="font-size: 0.75rem; max-height: 200px; overflow: auto; white-space: pre-wrap; word-break: break-all; background: var(--tg-surface-2); padding: 8px; border-radius: var(--radius);">${escapeHtml(pkg.entry_preview)}</pre>` : ''}
          ${isPending ? `
            <hr style="border: none; border-top: 1px solid var(--border); margin: 16px 0;" />
            <button class="btn btn-primary" id="btn-game-approve">승인</button>
            <div class="form-group" style="margin-top: 16px;">
              <label for="game-reject-reason">거절 사유 (교사에게 표시됨)</label>
              <input type="text" id="game-reject-reason" maxlength="1000" placeholder="예: 학생 개인정보가 들어 있습니다" />
            </div>
            <button class="btn btn-danger" id="btn-game-reject" style="margin-top: 8px;">거절</button>
          ` : ''}
          ${isApproved ? `
            <div style="margin-top: 16px; background: var(--tg-danger-soft); padding: 14px; border-radius: var(--radius); border: 1px solid var(--danger-border);">
              <h4 style="font-size: 0.95rem; font-weight: 700; color: var(--tg-danger); margin-bottom: 6px;">승인 철회</h4>
              <p style="font-size: 0.85rem; color: var(--tg-danger); margin-bottom: 8px;">마켓 게시도 함께 내려갑니다. 이미 설치한 사본은 회수되지 않습니다.</p>
              <div class="form-group">
                <label for="game-revoke-reason">철회 사유</label>
                <input type="text" id="game-revoke-reason" maxlength="1000" />
              </div>
              <button class="btn btn-danger" id="btn-game-revoke" style="margin-top: 8px;">승인 철회</button>
            </div>
          ` : ''}
        </div>
        <div class="modal-footer">
          <button type="button" class="btn btn-secondary" id="modal-close-bottom-btn">닫기</button>
        </div>
      </div>
    </div>
  `;
}

function renderAuditTab(): string {
  const rows = state.auditEvents.map((ev) => {
    const summary = ev.after_summary ? JSON.stringify(ev.after_summary) : '-';
    return `
      <tr>
        <td><small>${escapeHtml(ev.timestamp.slice(0, 19).replace('T', ' '))}</small></td>
        <td><code>${escapeHtml(ev.action)}</code></td>
        <td>${escapeHtml(ev.target_type)} / <code>${escapeHtml(ev.target_id)}</code></td>
        <td><small>${escapeHtml(ev.admin_uid.slice(0, 10))}...</small></td>
        <td><span class="badge ${ev.result === 'success' ? 'badge-active' : 'badge-rejected'}">${escapeHtml(ev.result)}</span></td>
        <td><small style="color: var(--text-muted); font-family: monospace;">${escapeHtml(summary)}</small></td>
      </tr>
    `;
  }).join('');

  return `
    <div class="action-bar">
      <div class="filter-group">
        <select id="audit-action-select" class="select-input">
          <option value="">모든 관리 작업</option>
          <option value="schools.create" ${state.auditActionFilter === 'schools.create' ? 'selected' : ''}>schools.create (학교 등록)</option>
          <option value="schools.update" ${state.auditActionFilter === 'schools.update' ? 'selected' : ''}>schools.update (학교 수정)</option>
          <option value="invites.issue" ${state.auditActionFilter === 'invites.issue' ? 'selected' : ''}>invites.issue (초대 코드 발급)</option>
          <option value="invites.rotate" ${state.auditActionFilter === 'invites.rotate' ? 'selected' : ''}>invites.rotate (초대 코드 회전)</option>
          <option value="invites.revoke" ${state.auditActionFilter === 'invites.revoke' ? 'selected' : ''}>invites.revoke (초대 코드 폐기)</option>
          <option value="join_requests.approve" ${state.auditActionFilter === 'join_requests.approve' ? 'selected' : ''}>join_requests.approve (가입 승인)</option>
          <option value="join_requests.reject" ${state.auditActionFilter === 'join_requests.reject' ? 'selected' : ''}>join_requests.reject (가입 반려)</option>
          <option value="join_requests.revoke_approval" ${state.auditActionFilter === 'join_requests.revoke_approval' ? 'selected' : ''}>join_requests.revoke_approval (승인 취소)</option>
        </select>
        <button class="btn btn-secondary btn-sm" id="btn-filter-audit">조회</button>
      </div>
    </div>

    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr>
            <th>일시 (UTC)</th>
            <th>동작</th>
            <th>대상</th>
            <th>수행자 UID</th>
            <th>결과</th>
            <th>변경 내용 요약 (비밀값 제외)</th>
          </tr>
        </thead>
        <tbody>
          ${rows.length > 0 ? rows : `<tr><td colspan="6" class="empty-state">감사 이력이 없습니다.</td></tr>`}
        </tbody>
      </table>
    </div>
  `;
}

function renderModalContent(): string {
  if (!state.activeModal) return '';

  if (state.activeModal === 'school_admins') {
    const data: { school: School; admins: SchoolAdmin[]; hasMore: boolean; loading: boolean; busy: boolean; error: string; setupUrl: string; setupEmailed?: boolean } = state.modalData;
    const rows = data.admins.map((item) => `
      <li><span class="school-admin-who">${escapeHtml(item.name)} · ${escapeHtml(item.email)} · ${item.state === 'active' ? '사용 중' : '해제됨'}</span>
        ${item.state === 'active' && state.admin?.permissions.includes('schools.write')
          ? `<button type="button" class="btn btn-secondary btn-sm btn-deactivate-school-admin" data-id="${escapeHtml(item.admin_id)}" ${data.busy ? 'disabled' : ''}>권한 해제</button>` : ''}
      </li>`).join('');
    return `
      <div class="modal-backdrop"><div class="modal-dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title">
        <div class="modal-header"><h3 id="modal-title">${escapeHtml(data.school.name)} 학교 관리자</h3><button class="modal-close" id="modal-close-btn" aria-label="닫기">&times;</button></div>
        <div class="modal-body">
          <p>학교별 학급 집계만 볼 수 있는 별도 계정입니다. 기존 교사·운영자와 다른 이메일을 사용해 주세요. 로그인 화면은 생각쑥쑥 홈 하단의 ‘학교 관리자 로그인’에서 열 수 있습니다.</p>
          ${data.error ? `<p role="alert">${escapeHtml(data.error)}</p>` : ''}
          ${data.loading ? '<p>목록을 불러오는 중입니다.</p>' : `<ul class="school-admin-list">${rows || '<li>지정된 관리자가 없습니다.</li>'}</ul>`}
          ${data.hasMore ? '<p>관리자가 100명을 넘어 일부만 표시됩니다.</p>' : ''}
          ${data.setupUrl ? `<p>${data.setupEmailed
            ? '비밀번호 설정 메일을 관리자 이메일로 보냈습니다. 메일이 오지 않았다면 아래 링크를 안전하게 전달해 주세요.'
            : '설정 메일을 보내지 못했습니다. 아래 비밀번호 설정 링크를 해당 관리자에게 안전하게 전달해 주세요.'} 창을 닫으면 이 링크는 사라집니다.</p><textarea id="school-admin-setup-url" readonly rows="3">${escapeHtml(data.setupUrl)}</textarea>` : ''}
          ${data.school.status === 'active' && state.admin?.permissions.includes('schools.write') ? `
            <form id="form-assign-school-admin">
              <div class="form-group"><label for="school-admin-name">관리자 이름</label><input id="school-admin-name" required maxlength="80"></div>
              <div class="form-group"><label for="school-admin-email">관리자 이메일</label><input id="school-admin-email" type="email" required maxlength="254"></div>
              <button type="submit" class="btn btn-primary" ${data.busy ? 'disabled' : ''}>관리자 지정</button>
            </form>` : ''}
        </div>
        <div class="modal-footer"><button type="button" class="btn btn-secondary" id="modal-close-bottom-btn">닫기</button></div>
      </div></div>`;
  }

  if (state.activeModal === 'create_school') {
    return `
      <div class="modal-backdrop">
        <div class="modal-dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title">
          <div class="modal-header">
            <h3 id="modal-title">새 학교 등록</h3>
            <button class="modal-close" id="modal-close-btn">&times;</button>
          </div>
          <form id="form-create-school">
            <div class="modal-body">
              <div class="form-group">
                <label for="create-school-name">학교명 *</label>
                <input type="text" id="create-school-name" required placeholder="예: 서울 생각 초등학교" minlength="2" maxlength="100" />
              </div>
              <div class="form-group">
                <label for="create-school-region">관할 지역/교육청 *</label>
                <input type="text" id="create-school-region" required placeholder="예: 서울특별시 종로구" minlength="2" maxlength="50" />
              </div>
              <div class="form-group">
                <label for="create-school-code">교육행정 기관코드 (선택)</label>
                <input type="text" id="create-school-code" placeholder="예: B100000000" maxlength="50" />
              </div>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" id="modal-cancel-btn">취소</button>
              <button type="submit" class="btn btn-primary">등록하기</button>
            </div>
          </form>
        </div>
      </div>
    `;
  }

  if (state.activeModal === 'edit_school') {
    const s: School = state.modalData;
    return `
      <div class="modal-backdrop">
        <div class="modal-dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title">
          <div class="modal-header">
            <h3 id="modal-title">학교 정보 수정</h3>
            <button class="modal-close" id="modal-close-btn">&times;</button>
          </div>
          <form id="form-edit-school">
            <div class="modal-body">
              <div class="form-group">
                <label>학교 식별자 (ID)</label>
                <input type="text" value="${escapeHtml(s.school_id)}" disabled />
              </div>
              <div class="form-group">
                <label for="edit-school-name">학교명 *</label>
                <input type="text" id="edit-school-name" required value="${escapeHtml(s.name)}" minlength="2" maxlength="100" />
              </div>
              <div class="form-group">
                <label for="edit-school-region">지역 *</label>
                <input type="text" id="edit-school-region" required value="${escapeHtml(s.region)}" minlength="2" maxlength="50" />
              </div>
              <div class="form-group">
                <label for="edit-school-code">기관 코드</label>
                <input type="text" id="edit-school-code" value="${escapeHtml(s.institution_code || '')}" maxlength="50" />
              </div>
              <div class="form-group">
                <label for="edit-school-status">운영 상태 *</label>
                <select id="edit-school-status" class="select-input">
                  <option value="active" ${s.status === 'active' ? 'selected' : ''}>정상 운영 (active)</option>
                  <option value="enrollment_closed" ${s.status === 'enrollment_closed' ? 'selected' : ''}>가입 일시 중단 (enrollment_closed)</option>
                  <option value="archived" ${s.status === 'archived' ? 'selected' : ''}>보관됨 (archived)</option>
                </select>
              </div>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" id="modal-cancel-btn">취소</button>
              <button type="submit" class="btn btn-primary">저장 (rev ${s.revision} 기준)</button>
            </div>
          </form>
        </div>
      </div>
    `;
  }

  if (state.activeModal === 'issue_invite') {
    const s = state.schools.find((x) => x.school_id === state.selectedSchoolId);
    return `
      <div class="modal-backdrop">
        <div class="modal-dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title">
          <div class="modal-header">
            <h3 id="modal-title">초대 코드 발급: ${escapeHtml(s?.name)}</h3>
            <button class="modal-close" id="modal-close-btn">&times;</button>
          </div>
          <form id="form-issue-invite">
            <div class="modal-body">
              <p style="font-size: 0.875rem; color: var(--text-muted);">
                학교 전용 초대 코드를 발급합니다. 최소 192비트 이상의 암호학적 엔트로피가 포함된 난수 코드가 생성되며 발급 즉시 단 1회 표시됩니다.
              </p>
              <div class="form-group">
                <label for="invite-max-uses">최대 가입 정원 (기본 100회) *</label>
                <input type="number" id="invite-max-uses" required value="100" min="1" max="10000" />
              </div>
              <div class="form-group">
                <label for="invite-expires-days">유효 기간 (일수, 기본 30일) *</label>
                <input type="number" id="invite-expires-days" required value="30" min="1" max="365" />
              </div>
              <div class="form-group">
                <label for="invite-memo">발급 메모 (선택)</label>
                <input type="text" id="invite-memo" placeholder="예: 2026학년도 연구학교 교사용" maxlength="500" />
              </div>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" id="modal-cancel-btn">취소</button>
              <button type="submit" class="btn btn-primary">코드 발급</button>
            </div>
          </form>
        </div>
      </div>
    `;
  }

  if (state.activeModal === 'rotate_invite') {
    const inv: Invite = state.modalData;
    return `
      <div class="modal-backdrop">
        <div class="modal-dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title">
          <div class="modal-header">
            <h3 id="modal-title">초대 코드 회전 (재발급)</h3>
            <button class="modal-close" id="modal-close-btn">&times;</button>
          </div>
          <form id="form-rotate-invite">
            <div class="modal-body">
              <p style="font-size: 0.875rem; color: var(--tg-warning); background: var(--tg-warning-soft); padding: 10px; border-radius: var(--tg-radius-sm);">
                ⚠️ 제${inv.generation}세대 초대 코드가 즉시 폐기(revoked)되며, 동일 학교에 대한 제${inv.generation + 1}세대 새 코드가 발급됩니다. 기존 코드로 이미 가입 완료된 교사 계정은 안전하게 유지됩니다.
              </p>
              <div class="form-group">
                <label for="rotate-max-uses">새 코드 최대 가입 정원 *</label>
                <input type="number" id="rotate-max-uses" required value="${inv.max_uses}" min="1" max="10000" />
              </div>
              <div class="form-group">
                <label for="rotate-expires-days">새 코드 유효 기간 (일수) *</label>
                <input type="number" id="rotate-expires-days" required value="30" min="1" max="365" />
              </div>
              <div class="form-group">
                <label for="rotate-memo">회전 사유 / 메모</label>
                <input type="text" id="rotate-memo" placeholder="예: 정기 코드 교체" maxlength="500" />
              </div>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" id="modal-cancel-btn">취소</button>
              <button type="submit" class="btn btn-primary">회전 및 새 코드 발급</button>
            </div>
          </form>
        </div>
      </div>
    `;
  }

  if (state.activeModal === 'review_request') {
    const req: JoinRequest = state.modalData;

    return `
      <div class="modal-backdrop">
        <div class="modal-dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title">
          <div class="modal-header">
            <h3 id="modal-title">교사 가입 신청 상세</h3>
            <button class="modal-close" id="modal-close-btn">&times;</button>
          </div>
          <div class="modal-body">
            <div style="background: var(--tg-surface-2); padding: 14px; border-radius: var(--radius); font-size: 0.875rem; display: flex; flex-direction: column; gap: 6px;">
              <div>신청자 이름: <strong>${escapeHtml(req.name)}</strong></div>
              <div>신청자 이메일: <strong>${escapeHtml(req.email)}</strong></div>
              <div>신청 대상 학교: <strong>${escapeHtml(req.school_name || req.school_id)}</strong></div>
              <div>신청 접수 일시: ${escapeHtml(req.created_at)}</div>
              <div>현재 상태: <strong>${escapeHtml(req.status)}</strong> (rev ${req.revision})</div>
              ${req.public_reason ? `<div>공개 사유: ${escapeHtml(req.public_reason)}</div>` : ''}
            </div>

            <p style="margin-top: 12px; font-size: 0.85rem; color: var(--text-muted);">
              교사 가입 신청의 승인·반려·승인 취소는 해당 학교의 학교 관리자가 학교 관리자 화면에서 합니다. 이 화면에서는 진행 상황만 볼 수 있습니다.
            </p>
          </div>
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" id="modal-close-bottom-btn">닫기</button>
          </div>
        </div>
      </div>
    `;
  }

  if (state.activeModal === 'review_game' && state.modalData) {
    return renderGameReviewModal(state.modalData as GameSubmission);
  }

  if (state.activeModal === 'school_members' && state.selectedMemberSchool) {
    return renderSchoolMembersModal();
  }

  return '';
}

function renderSchoolMembersModal(): string {
  const school = state.selectedMemberSchool!;
  const members = state.schoolMembers;
  const preview = state.previewMembershipLinkData;

  const memberRows = members.map((m) => {
    let stateBadge = `<span class="badge badge-active">정상 소속</span>`;
    if (m.state === 'suspended') {
      stateBadge = `<span class="badge badge-closed">소속 중지</span>`;
    } else if (m.state === 'legacy_unassigned') {
      stateBadge = `<span class="badge badge-archived">미배정</span>`;
    }

    return `
      <tr>
        <td><code>${escapeHtml(m.teacher_id)}</code></td>
        <td><strong>${escapeHtml(m.display_name || '-')}</strong></td>
        <td>${escapeHtml(m.masked_email || '-')}</td>
        <td>${stateBadge}</td>
        <td><small>${escapeHtml(m.joined_at ? m.joined_at.slice(0, 10) : '-')}</small></td>
        <td><small>rev ${m.revision}</small></td>
      </tr>
    `;
  }).join('');

  const modalAlertHtml = state.membershipModalError
    ? `<div class="alert alert-danger" style="margin-bottom: 12px;">${escapeHtml(state.membershipModalError)}</div>`
    : state.membershipModalSuccess
    ? `<div class="alert alert-info" style="margin-bottom: 12px;">${escapeHtml(state.membershipModalSuccess)}</div>`
    : '';

  return `
    <div class="modal-backdrop">
      <div class="modal-dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title" style="max-width: 820px;">
        <div class="modal-header">
          <div>
            <h3 id="modal-title">[${escapeHtml(school.name)}] 소속 교사 명부 및 기존 계정 연결</h3>
            <small style="color: var(--text-muted); font-family: monospace;">학교 ID: ${escapeHtml(school.school_id)}</small>
          </div>
          <button class="modal-close" id="modal-close-btn">&times;</button>
        </div>
        <div class="modal-body">
          ${modalAlertHtml}

          <!-- Section 1: Member Directory -->
          <div>
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
              <h4 style="font-size: 1rem; font-weight: 700;">소속 교사 명부 (schoolMemberships)</h4>
              <div style="display: flex; gap: 8px; align-items: center;">
                <select id="member-state-filter" class="select-input" style="padding: 4px 8px; font-size: 0.8rem;">
                  <option value="" ${state.schoolMembersFilterState === '' ? 'selected' : ''}>전체 상태</option>
                  <option value="active" ${state.schoolMembersFilterState === 'active' ? 'selected' : ''}>정상 소속 (active)</option>
                  <option value="suspended" ${state.schoolMembersFilterState === 'suspended' ? 'selected' : ''}>중지 (suspended)</option>
                  <option value="legacy_unassigned" ${state.schoolMembersFilterState === 'legacy_unassigned' ? 'selected' : ''}>미배정 (legacy_unassigned)</option>
                </select>
                <button class="btn btn-secondary btn-sm" id="btn-refresh-members">새로고침</button>
              </div>
            </div>

            <div class="table-container" style="max-height: 220px; overflow-y: auto; border: 1px solid var(--border); border-radius: var(--radius);">
              <table class="data-table" style="font-size: 0.85rem;">
                <thead>
                  <tr>
                    <th>교사 식별자(ID)</th>
                    <th>교사명</th>
                    <th>이메일</th>
                    <th>상태</th>
                    <th>소속일</th>
                    <th>버전</th>
                  </tr>
                </thead>
                <tbody>
                  ${members.length > 0 ? memberRows : `<tr><td colspan="6" class="empty-state" style="padding: 24px;">등록된 소속 교사가 없습니다.</td></tr>`}
                </tbody>
              </table>
            </div>
            <div style="display: flex; justify-content: space-between; align-items: center; margin-top: 6px;">
              <small style="color: var(--text-muted);">총 ${state.schoolMembersTotal}명 조회됨</small>
              ${state.schoolMembersHasMore ? `<button class="btn btn-secondary btn-sm" id="btn-load-more-members">다음 페이지 조회 &gt;</button>` : ''}
            </div>
          </div>

          <hr style="border: none; border-top: 1px solid var(--border); margin: 8px 0;" />

          <!-- Section 2: Link Existing Teacher (Stage 4) -->
          <div style="background: var(--tg-surface-2); padding: 16px; border-radius: var(--radius); border: 1px solid var(--border);">
            <h4 style="font-size: 1rem; font-weight: 700; margin-bottom: 6px;">기존 교사 계정 소속 연결 (4단계 호환)</h4>
            <p style="font-size: 0.85rem; color: var(--text-muted); margin-bottom: 12px; line-height: 1.5;">
              기존 교사는 재가입이나 비밀번호 재설정 없이 본인 확인된 식별자(Teacher ID)로 본 학교에 연결할 수 있습니다.
              연결 후 생성되는 새 학급에는 본 학교 ID가 자동으로 연동되며, 기존 학급·학생·답안 데이터는 안전하게 보존됩니다.
            </p>

            <div style="display: flex; gap: 8px; align-items: center; margin-bottom: 12px;">
              <input
                type="text"
                id="link-teacher-id-input"
                class="search-input"
                placeholder="연결할 교사 식별자 입력 (예: teacher_legacy_001)"
                style="flex: 1;"
                value="${escapeHtml(state.membershipLinkTeacherIdInput)}"
              />
              <button class="btn btn-primary btn-sm" id="btn-preview-membership-link" ${state.isMembershipPreviewLoading ? 'disabled' : ''}>
                ${state.isMembershipPreviewLoading ? '조회 중...' : '소속 연결 미리보기'}
              </button>
            </div>

            ${preview ? `
              <div style="background: var(--tg-surface); border: 1px solid var(--tg-line-strong); border-radius: var(--radius); padding: 14px; margin-top: 10px;">
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                  <strong style="color: var(--tg-accent-text); font-size: 0.95rem;">미리보기 검증 완료</strong>
                  <small style="color: var(--text-muted);">만료 예정: ${escapeHtml(preview.expires_at.slice(11, 19))} (15분 유효)</small>
                </div>
                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px; font-size: 0.875rem; margin-bottom: 12px;">
                  <div>대상 교사: <strong>${escapeHtml(preview.teacher_name)}</strong> (<code>${escapeHtml(preview.teacher_id)}</code>)</div>
                  <div>마스킹 이메일: <code>${escapeHtml(preview.masked_email)}</code></div>
                  <div>현재 소속 상태: <span class="badge ${preview.current_state === 'active' ? 'badge-active' : 'badge-archived'}">${escapeHtml(preview.current_state)}</span></div>
                  <div>변경 목표 상태: <span class="badge badge-active">active (정상 소속)</span></div>
                  <div>연결 학교: <strong>${escapeHtml(preview.school_name)}</strong> (<code>${escapeHtml(preview.school_id)}</code>)</div>
                  <div>예상 소속 버전: <code>rev ${preview.expected_revision + 1}</code></div>
                </div>
                <div style="background: var(--tg-accent-soft); padding: 10px; border-radius: var(--tg-radius-sm); font-size: 0.8rem; color: var(--tg-accent-text); margin-bottom: 12px;">
                  ℹ️ 확정 시 <code>schoolMemberships</code> 컬렉션에 공인 소속 문서가 즉시 활성화되며 감사 로그에 기록됩니다. 교사 계정의 비밀번호와 기존 학급 자료는 일체 변경되지 않습니다.
                </div>
                <div style="display: flex; justify-content: flex-end; gap: 8px;">
                  <button type="button" class="btn btn-secondary btn-sm" id="btn-cancel-preview">미리보기 취소</button>
                  <button type="button" class="btn btn-primary btn-sm" id="btn-commit-membership-link" ${state.isMembershipCommitLoading ? 'disabled' : ''}>
                    ${state.isMembershipCommitLoading ? '연결 처리 중...' : '소속 연결 확정'}
                  </button>
                </div>
              </div>
            ` : ''}
          </div>
        </div>
        <div class="modal-footer">
          <button type="button" class="btn btn-secondary" id="modal-close-bottom-btn">닫기</button>
        </div>
      </div>
    </div>
  `;
}

async function loadSchoolMembers(schoolId: string, cursor?: string) {
  state.schoolMembersLoading = true;
  try {
    const res = await fetchSchoolMembers(schoolId, {
      state: state.schoolMembersFilterState || undefined,
      page_size: 20,
      cursor: cursor,
    });
    if (cursor) {
      state.schoolMembers = [...state.schoolMembers, ...res.members];
    } else {
      state.schoolMembers = res.members;
    }
    state.schoolMembersTotal = res.total_count;
    state.schoolMembersNextCursor = res.next_cursor || null;
    state.schoolMembersHasMore = !!res.has_more;
  } catch (err: any) {
    state.membershipModalError = err.message || '소속 교사 명부를 불러오는 중 오류가 발생했습니다.';
  } finally {
    state.schoolMembersLoading = false;
    render();
  }
}

function attachDashboardEvents() {
  // Logout
  const logoutBtn = document.getElementById('logout-btn');
  if (logoutBtn) {
    logoutBtn.addEventListener('click', async () => {
      try {
        await logoutAdminSession();
        await logout();
      } catch (err) {
        console.error('Logout error:', err);
      }
      state.admin = null;
      state.activeModal = null;
      state.modalData = null;
      render();
    });
  }

  // Clear messages
  const clearErrBtn = document.getElementById('clear-err-btn');
  if (clearErrBtn) {
    clearErrBtn.addEventListener('click', () => {
      state.errorMessage = null;
      render();
    });
  }
  const clearInfoBtn = document.getElementById('clear-info-btn');
  if (clearInfoBtn) {
    clearInfoBtn.addEventListener('click', () => {
      state.infoMessage = null;
      render();
    });
  }

  // Tabs
  document.querySelectorAll('.tab-btn').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      const target = (e.currentTarget as HTMLElement).dataset.tab as any;
      if (target) await showTab(target);
    });
  });

  // Home quick buttons
  const goReqBtn = document.getElementById('btn-go-requests');
  if (goReqBtn) {
    goReqBtn.addEventListener('click', async () => {
      await showTab('join_requests');
    });
  }
  const goSchBtn = document.getElementById('btn-go-schools');
  if (goSchBtn) {
    goSchBtn.addEventListener('click', async () => {
      await showTab('schools');
    });
  }

  // Schools tab events
  const schSearchBtn = document.getElementById('btn-school-search');
  if (schSearchBtn) {
    schSearchBtn.addEventListener('click', async () => {
      const sInput = document.getElementById('school-search-input') as HTMLInputElement;
      const sSelect = document.getElementById('school-status-select') as HTMLSelectElement;
      state.schoolSearch = sInput.value.trim();
      state.schoolStatusFilter = sSelect.value;
      await refreshData();
      render();
    });
  }

  const openCreateSchBtn = document.getElementById('btn-open-create-school');
  if (openCreateSchBtn) {
    openCreateSchBtn.addEventListener('click', () => {
      state.activeModal = 'create_school';
      render();
    });
  }

  document.querySelectorAll('.btn-edit-school').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      const id = (e.currentTarget as HTMLElement).dataset.id;
      const school = state.schools.find((s) => s.school_id === id);
      if (school) {
        state.activeModal = 'edit_school';
        state.modalData = school;
        render();
      }
    });
  });

  document.querySelectorAll('.btn-school-invites').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      const id = (e.currentTarget as HTMLElement).dataset.id;
      if (id) {
        state.selectedSchoolId = id;
        state.activeTab = 'invites';
        await refreshData();
        render();
      }
    });
  });

  document.querySelectorAll('.btn-school-members').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      const id = (e.currentTarget as HTMLElement).dataset.id;
      const school = state.schools.find((s) => s.school_id === id);
      if (school) {
        state.selectedMemberSchool = school;
        state.activeModal = 'school_members';
        state.previewMembershipLinkData = null;
        state.membershipModalError = null;
        state.membershipModalSuccess = null;
        state.schoolMembersFilterState = '';
        state.membershipLinkTeacherIdInput = '';
        render();
        await loadSchoolMembers(school.school_id);
      }
    });
  });

  document.querySelectorAll('.btn-school-admins').forEach((btn) => {
    btn.addEventListener('click', async (event) => {
      const school = state.schools.find(s => s.school_id === (event.currentTarget as HTMLElement).dataset.id);
      if (!school) return;
      const data = {school, admins: [] as SchoolAdmin[], hasMore: false, loading: true, busy: false, error: '', setupUrl: ''};
      state.activeModal = 'school_admins'; state.modalData = data; render();
      try {
        const result = await fetchSchoolAdmins(school.school_id);
        data.admins = result.admins; data.hasMore = result.has_more;
      } catch (err: any) { data.error = err.message || '학교 관리자 목록을 불러오지 못했습니다.'; }
      finally { data.loading = false; if (state.modalData === data) render(); }
    });
  });

  // Invites tab events
  const invSchoolSelect = document.getElementById('invite-school-select') as HTMLSelectElement;
  if (invSchoolSelect) {
    invSchoolSelect.addEventListener('change', async () => {
      state.selectedSchoolId = invSchoolSelect.value;
      state.oneTimeSecretCode = null;
      await refreshData();
      render();
    });
  }

  const openIssueInvBtn = document.getElementById('btn-open-issue-invite');
  if (openIssueInvBtn) {
    openIssueInvBtn.addEventListener('click', () => {
      state.activeModal = 'issue_invite';
      render();
    });
  }

  const copyCodeBtn = document.getElementById('btn-copy-code');
  if (copyCodeBtn && state.oneTimeSecretCode) {
    copyCodeBtn.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(state.oneTimeSecretCode!.code);
        copyCodeBtn.textContent = '복사 완료!';
        setTimeout(() => {
          if (copyCodeBtn) copyCodeBtn.textContent = '코드 복사';
        }, 2000);
      } catch {
        alert('클립보드 복사에 실패했습니다. 수동으로 텍스트를 복사하세요.');
      }
    });
  }

  const dismissCodeBtn = document.getElementById('btn-dismiss-code');
  if (dismissCodeBtn) {
    dismissCodeBtn.addEventListener('click', () => {
      state.oneTimeSecretCode = null;
      render();
    });
  }

  document.querySelectorAll('.btn-rotate-invite').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      const id = (e.currentTarget as HTMLElement).dataset.id;
      const inv = state.invites.find((x) => x.invite_id === id);
      if (inv) {
        state.activeModal = 'rotate_invite';
        state.modalData = inv;
        render();
      }
    });
  });

  document.querySelectorAll('.btn-revoke-invite').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      const id = (e.currentTarget as HTMLElement).dataset.id;
      const rev = parseInt((e.currentTarget as HTMLElement).dataset.rev || '1', 10);
      if (id && confirm('정말 이 초대 코드를 폐기하시겠습니까? 폐기 후에는 새 가입 신청을 접수할 수 없습니다.')) {
        try {
          await revokeInvite(id, { expected_revision: rev });
          state.infoMessage = '초대 코드가 성공적으로 폐기되었습니다.';
          await refreshData();
          render();
        } catch (err: any) {
          state.errorMessage = err.message || '초대 코드 폐기에 실패했습니다.';
          render();
        }
      }
    });
  });

  // Join Requests tab events
  const filterReqBtn = document.getElementById('btn-filter-requests');
  if (filterReqBtn) {
    filterReqBtn.addEventListener('click', async () => {
      const sSelect = document.getElementById('req-school-select') as HTMLSelectElement;
      const stSelect = document.getElementById('req-status-select') as HTMLSelectElement;
      state.requestSchoolFilter = sSelect.value;
      state.requestStatusFilter = stSelect.value;
      await refreshData();
      render();
    });
  }

  document.querySelectorAll('.btn-review-request').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      const id = (e.currentTarget as HTMLElement).dataset.id;
      const req = state.joinRequests.find((r) => r.request_id === id);
      if (req) {
        state.activeModal = 'review_request';
        state.modalData = req;
        render();
      }
    });
  });

  // Audit filter event
  const filterAuditBtn = document.getElementById('btn-filter-audit');
  if (filterAuditBtn) {
    filterAuditBtn.addEventListener('click', async () => {
      const actSelect = document.getElementById('audit-action-select') as HTMLSelectElement;
      state.auditActionFilter = actSelect.value;
      await refreshData();
      render();
    });
  }

  // Modal events
  const closeBtn = document.getElementById('modal-close-btn');
  const cancelBtn = document.getElementById('modal-cancel-btn');
  const closeBtmBtn = document.getElementById('modal-close-bottom-btn');
  const closeModal = () => {
    state.activeModal = null;
    state.modalData = null;
    state.selectedMemberSchool = null;
    state.previewMembershipLinkData = null;
    state.membershipModalError = null;
    state.membershipModalSuccess = null;
    render();
  };
  if (closeBtn) closeBtn.addEventListener('click', closeModal);
  if (cancelBtn) cancelBtn.addEventListener('click', closeModal);
  if (closeBtmBtn) closeBtmBtn.addEventListener('click', closeModal);

  closeActiveModal = closeModal;
  if (!modalKeyListenerAttached) {
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && state.activeModal && closeActiveModal) {
        event.preventDefault();
        closeActiveModal();
      }
    });
    modalKeyListenerAttached = true;
  }

  if (state.activeModal) {
    const dialog = document.querySelector<HTMLElement>('.modal-dialog');
    if (dialog && !dialog.contains(document.activeElement)) {
      const firstField = dialog.querySelector<HTMLElement>(
        'input:not([disabled]), select:not([disabled]), textarea:not([disabled])');
      (firstField || dialog.querySelector<HTMLElement>('.modal-close'))?.focus();
    }
  }

  const schoolAdminForm = document.getElementById('form-assign-school-admin');
  if (schoolAdminForm) schoolAdminForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const data = state.modalData;
    if (!data || data.busy) return;
    const name = (document.getElementById('school-admin-name') as HTMLInputElement).value.trim();
    const email = (document.getElementById('school-admin-email') as HTMLInputElement).value.trim();
    if (!confirm(`${data.school.name}의 학교 관리자로 ${name} (${email})을 지정할까요?`)) return;
    data.busy = true; data.error = ''; data.setupUrl = ''; data.setupEmailed = false; render();
    try {
      const result = await assignSchoolAdmin(data.school.school_id, {name, email});
      data.setupUrl = result.setup_url || '';
      data.setupEmailed = result.setup_email_status === 'sent';
      if (!data.setupUrl) data.error = '계정은 지정됐지만 설정 링크를 만들지 못했습니다. 같은 이메일로 다시 지정해 링크를 발급해 주세요.';
      try {
        const list = await fetchSchoolAdmins(data.school.school_id);
        data.admins = list.admins; data.hasMore = list.has_more;
      } catch { data.error = '계정은 지정됐지만 목록을 새로고침하지 못했습니다. 설정 링크를 먼저 안전하게 보관해 주세요.'; }
    } catch (err: any) { data.error = err.message || '학교 관리자 지정에 실패했습니다.'; }
    finally { data.busy = false; if (state.modalData === data) render(); }
  });

  document.querySelectorAll('.btn-deactivate-school-admin').forEach((button) => {
    button.addEventListener('click', async (event) => {
      const data = state.modalData;
      const adminId = (event.currentTarget as HTMLElement).dataset.id;
      if (!data || !adminId || data.busy || !confirm('이 학교 관리자의 권한을 해제할까요? 해제한 이메일은 다시 지정할 수 없습니다.')) return;
      data.busy = true; data.error = ''; data.setupUrl = ''; render();
      try {
        await deactivateSchoolAdmin(data.school.school_id, adminId);
        const result = await fetchSchoolAdmins(data.school.school_id);
        data.admins = result.admins; data.hasMore = result.has_more;
      } catch (err: any) { data.error = err.message || '학교 관리자 권한을 해제하지 못했습니다.'; }
      finally { data.busy = false; if (state.modalData === data) render(); }
    });
  });

  // School Members Modal events (Stage 4)
  const memberStateFilter = document.getElementById('member-state-filter') as HTMLSelectElement;
  if (memberStateFilter) {
    memberStateFilter.addEventListener('change', async () => {
      state.schoolMembersFilterState = memberStateFilter.value;
      if (state.selectedMemberSchool) {
        await loadSchoolMembers(state.selectedMemberSchool.school_id);
      }
    });
  }

  const btnRefreshMembers = document.getElementById('btn-refresh-members');
  if (btnRefreshMembers) {
    btnRefreshMembers.addEventListener('click', async () => {
      if (state.selectedMemberSchool) {
        await loadSchoolMembers(state.selectedMemberSchool.school_id);
      }
    });
  }

  const btnLoadMoreMembers = document.getElementById('btn-load-more-members');
  if (btnLoadMoreMembers && state.schoolMembersNextCursor) {
    btnLoadMoreMembers.addEventListener('click', async () => {
      if (state.selectedMemberSchool && state.schoolMembersNextCursor) {
        await loadSchoolMembers(state.selectedMemberSchool.school_id, state.schoolMembersNextCursor);
      }
    });
  }

  const btnPreviewLink = document.getElementById('btn-preview-membership-link');
  if (btnPreviewLink) {
    btnPreviewLink.addEventListener('click', async () => {
      const input = document.getElementById('link-teacher-id-input') as HTMLInputElement;
      const teacherId = input ? input.value.trim() : '';
      state.membershipLinkTeacherIdInput = teacherId;
      if (!teacherId) {
        state.membershipModalError = '연결할 교사 식별자(Teacher ID)를 입력해 주세요.';
        render();
        return;
      }
      if (!state.selectedMemberSchool) return;

      state.isMembershipPreviewLoading = true;
      state.membershipModalError = null;
      state.membershipModalSuccess = null;
      render();

      try {
        const preview = await previewMembershipLink({
          teacher_id: teacherId,
          school_id: state.selectedMemberSchool.school_id,
        });
        state.previewMembershipLinkData = preview;
      } catch (err: any) {
        state.membershipModalError = err.message || '소속 연결 미리보기 조회에 실패했습니다.';
      } finally {
        state.isMembershipPreviewLoading = false;
        render();
      }
    });
  }

  const btnCancelPrev = document.getElementById('btn-cancel-preview');
  if (btnCancelPrev) {
    btnCancelPrev.addEventListener('click', () => {
      state.previewMembershipLinkData = null;
      state.membershipModalError = null;
      render();
    });
  }

  const btnCommitLink = document.getElementById('btn-commit-membership-link');
  if (btnCommitLink && state.previewMembershipLinkData && state.selectedMemberSchool) {
    btnCommitLink.addEventListener('click', async () => {
      const prev = state.previewMembershipLinkData!;
      const school = state.selectedMemberSchool!;
      const reqId = 'req_' + Math.random().toString(36).substring(2, 10) + Date.now().toString(36);

      state.isMembershipCommitLoading = true;
      state.membershipModalError = null;
      state.membershipModalSuccess = null;
      render();

      try {
        await commitMembershipLink({
          request_id: reqId,
          teacher_id: prev.teacher_id,
          school_id: prev.school_id,
          preview_token: prev.preview_token,
          expected_revision: prev.expected_revision,
        });
        state.membershipModalSuccess = `'${prev.teacher_name}' 교사의 '${school.name}' 소속 연결이 확정되었습니다.`;
        state.previewMembershipLinkData = null;
        state.membershipLinkTeacherIdInput = '';
        await loadSchoolMembers(school.school_id);
      } catch (err: any) {
        state.membershipModalError = err.message || '소속 연결 확정에 실패했습니다.';
      } finally {
        state.isMembershipCommitLoading = false;
        render();
      }
    });
  }

  // Form: Create School
  const formCreateSch = document.getElementById('form-create-school');
  if (formCreateSch) {
    formCreateSch.addEventListener('submit', async (e) => {
      e.preventDefault();
      const name = (document.getElementById('create-school-name') as HTMLInputElement).value.trim();
      const region = (document.getElementById('create-school-region') as HTMLInputElement).value.trim();
      const code = (document.getElementById('create-school-code') as HTMLInputElement).value.trim();

      try {
        const created = await createSchool({
          name,
          region,
          institution_code: code || undefined,
        });
        state.infoMessage = `학교 '${created.school.name}'이(가) 등록되었습니다.`;
        closeModal();
        await refreshData();
        render();
      } catch (err: any) {
        state.errorMessage = err.message || '학교 등록에 실패했습니다.';
        render();
      }
    });
  }

  // Form: Edit School
  const formEditSch = document.getElementById('form-edit-school');
  if (formEditSch) {
    formEditSch.addEventListener('submit', async (e) => {
      e.preventDefault();
      const s: School = state.modalData;
      const name = (document.getElementById('edit-school-name') as HTMLInputElement).value.trim();
      const region = (document.getElementById('edit-school-region') as HTMLInputElement).value.trim();
      const code = (document.getElementById('edit-school-code') as HTMLInputElement).value.trim();
      const status = (document.getElementById('edit-school-status') as HTMLSelectElement).value;

      try {
        await updateSchool(s.school_id, {
          name,
          region,
          institution_code: code || undefined,
          status,
          expected_revision: s.revision,
        });
        state.infoMessage = `학교 '${name}' 정보가 업데이트되었습니다.`;
        closeModal();
        await refreshData();
        render();
      } catch (err: any) {
        state.errorMessage = err.message || '학교 수정에 실패했습니다. (동시 수정 충돌일 수 있습니다.)';
        render();
      }
    });
  }

  // Form: Issue Invite
  const formIssueInv = document.getElementById('form-issue-invite');
  if (formIssueInv) {
    formIssueInv.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (!state.selectedSchoolId) return;
      const maxUses = parseInt((document.getElementById('invite-max-uses') as HTMLInputElement).value, 10);
      const expiresDays = parseInt((document.getElementById('invite-expires-days') as HTMLInputElement).value, 10);
      const memo = (document.getElementById('invite-memo') as HTMLInputElement).value.trim();

      try {
        const res = await issueInvite(state.selectedSchoolId, {
          max_uses: maxUses,
          expires_days: expiresDays,
          memo: memo || undefined,
        });
        closeModal();
        state.oneTimeSecretCode = {
          code: res.code,
          title: `제${res.invite.generation}세대 초대 코드 발급 완료`,
          expiresAt: res.invite.expires_at,
        };
        await refreshData();
        render();
      } catch (err: any) {
        state.errorMessage = err.message || '초대 코드 발급에 실패했습니다.';
        render();
      }
    });
  }

  // Form: Rotate Invite
  const formRotateInv = document.getElementById('form-rotate-invite');
  if (formRotateInv) {
    formRotateInv.addEventListener('submit', async (e) => {
      e.preventDefault();
      const inv: Invite = state.modalData;
      const maxUses = parseInt((document.getElementById('rotate-max-uses') as HTMLInputElement).value, 10);
      const expiresDays = parseInt((document.getElementById('rotate-expires-days') as HTMLInputElement).value, 10);
      const memo = (document.getElementById('rotate-memo') as HTMLInputElement).value.trim();

      try {
        const res = await rotateInvite(inv.invite_id, {
          expected_revision: inv.revision,
          max_uses: maxUses,
          expires_days: expiresDays,
          memo: memo || undefined,
        });
        closeModal();
        state.oneTimeSecretCode = {
          code: res.code,
          title: `제${res.invite.generation}세대 회전 초대 코드 발급 완료`,
          expiresAt: res.invite.expires_at,
        };
        await refreshData();
        render();
      } catch (err: any) {
        state.errorMessage = err.message || '초대 코드 회전에 실패했습니다.';
        render();
      }
    });
  }

  // School applications: filter, approve, reject
  document.getElementById('btn-filter-school-apps')?.addEventListener('click', async () => {
    state.schoolApplicationStatus = (document.getElementById('school-app-status') as HTMLSelectElement).value;
    state.schoolApplicationSetup = null;
    await refreshData();
    render();
  });
  document.querySelectorAll('.btn-school-app-approve').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      const id = (e.currentTarget as HTMLElement).dataset.id;
      const app = state.schoolApplications.find((row) => row.application_id === id);
      if (!app) return;
      (e.currentTarget as HTMLButtonElement).disabled = true;
      try {
        const result = await approveSchoolApplication(app.application_id, app.revision);
        const url = result.school_admin?.setup_url || '';
        const emailed = result.school_admin?.setup_email_status === 'sent';
        state.schoolApplicationSetup = url ? { school: app.school_name, url, emailed } : null;
        state.infoMessage = emailed
          ? `'${app.school_name}' 학교를 승인하고, 신청자에게 비밀번호 설정 메일을 보냈습니다.`
          : url
            ? `'${app.school_name}' 학교를 승인하고 학교 관리자를 지정했습니다. 설정 메일은 보내지 못했으니 아래 링크를 전달해 주세요.`
            : `'${app.school_name}' 학교를 승인했습니다. 설정 링크를 만들지 못했으니 학교 관리 탭에서 같은 이메일로 다시 지정해 주세요.`;
      } catch (err: any) {
        state.errorMessage = err.message || '학교 신청을 승인하지 못했습니다. 다시 시도하면 이미 만든 학교를 그대로 씁니다.';
      }
      await refreshData();
      render();
    });
  });
  document.querySelectorAll('.btn-school-app-reject').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      const id = (e.currentTarget as HTMLElement).dataset.id;
      const app = state.schoolApplications.find((row) => row.application_id === id);
      if (!app) return;
      const reason = (document.getElementById(`school-app-reason-${app.application_id}`) as HTMLInputElement | null)?.value.trim();
      try {
        await rejectSchoolApplication(app.application_id, app.revision, reason || undefined);
        state.infoMessage = `'${app.school_name}' 학교 신청을 반려했습니다.`;
      } catch (err: any) {
        state.errorMessage = err.message || '학교 신청을 반려하지 못했습니다.';
      }
      await refreshData();
      render();
    });
  });

  // Game reviews: filter, open detail, decide
  document.getElementById('btn-filter-game-reviews')?.addEventListener('click', async () => {
    state.gameReviewStatus = (document.getElementById('game-review-status') as HTMLSelectElement).value;
    await refreshData();
    render();
  });

  document.querySelectorAll('.btn-review-game').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      const id = (e.currentTarget as HTMLElement).dataset.id;
      if (!id) return;
      try {
        state.modalData = (await getGameReview(id)).submission;
        state.activeModal = 'review_game';
      } catch (err: any) {
        state.errorMessage = err.message || '게임 제출물을 불러오지 못했습니다.';
      }
      render();
    });
  });

  const decideGame = async (action: 'approve' | 'reject' | 'revoke', reasonInputId?: string) => {
    const game: GameSubmission = state.modalData;
    const reason = reasonInputId
      ? (document.getElementById(reasonInputId) as HTMLInputElement).value.trim()
      : undefined;
    if (reasonInputId && !reason) {
      state.errorMessage = '사유를 입력해 주세요.';
      render();
      return;
    }
    try {
      await decideGameReview(game.id, action, reason);
      const verb = action === 'approve' ? '승인했습니다' : action === 'reject' ? '거절했습니다' : '승인을 철회했습니다';
      state.infoMessage = `'${game.title}' 게임을 ${verb}.`;
      closeModal();
      await refreshData();
      render();
    } catch (err: any) {
      state.errorMessage = err.message || '게임 검토 결과를 저장하지 못했습니다.';
      render();
    }
  };
  document.getElementById('btn-game-approve')?.addEventListener('click', () => decideGame('approve'));
  document.getElementById('btn-game-reject')?.addEventListener('click', () => decideGame('reject', 'game-reject-reason'));
  document.getElementById('btn-game-revoke')?.addEventListener('click', () => decideGame('revoke', 'game-revoke-reason'));

}

// Start app
window.addEventListener('admin-session-expired', (event: Event) => {
  const detail = (event as CustomEvent<{ message?: string }>).detail;
  state.admin = null;
  state.loginError = null;
  state.infoMessage = null;
  state.errorMessage = null;
  state.reauthMessage = detail?.message || '관리자 로그인 세션이 만료되었습니다. 다시 로그인해 주세요.';
  state.activeModal = null;
  state.modalData = null;
  render();
});

document.addEventListener('DOMContentLoaded', init);
