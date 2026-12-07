import './fonts';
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
  syncMembershipLink,
  revokeInvite,
  rotateInvite,
  updateSchool,
  deactivateSchoolAdmin,
  touchAdminSession,
} from './api';
import { createSessionActivity } from './session-activity';
import { appAlert, appConfirm, appConfirmWithInput, confirmIsOpen } from './confirm-dialog';
import { joinStatusLabel, loginErrorText, shortDate, shortDateTime, shortTime } from './messages';
import { AUDIT_ACTION_GROUPS, auditActionLabel, auditActor, auditResult, auditSummary, auditTargetType, hideFinishedStarts } from './audit-words';
import { hasOpenRowMenu, installRowMenus, rowMenu } from './row-menu';
import { onAuthStateChanged } from 'firebase/auth';
import { auth, loginWithEmailAndPassword, logout } from './auth';
import { bindThemeToggle, getTheme, themeToggleHtml } from './theme';
import { stageGo, stageStart, stageStop, stageSync } from './room/stage';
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
  // Email typed in a failed login, so the redrawn form keeps it. Cleared on success.
  loginEmail: string;
  infoMessage: string | null;
  // A list that could not be refreshed (shown with a retry button; the old rows stay below).
  loadError: string | null;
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
  // Home counts: filled while the home view loads and kept when a request fails.
  pendingSchoolApplicationsCount: number;
  pendingGameReviewsCount: number;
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
  auditLoaded: boolean;
  // The room whose list is being fetched for the first time (shown as "loading" in the table).
  loadingTab: AppState['activeTab'] | null;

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
  membershipSyncTeacherId: string | null;
  // How many times "다시 반영" failed for that teacher, so a repeated failure does not read the same.
  membershipSyncAttempts: number;
  membershipSyncBusy: boolean;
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
  loginEmail: '',
  infoMessage: null,
  loadError: null,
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
  pendingSchoolApplicationsCount: 0,
  pendingGameReviewsCount: 0,
  requestStatusFilter: '',
  requestSchoolFilter: '',

  gameReviews: [],
  schoolApplications: [],
  schoolApplicationStatus: 'pending',
  schoolApplicationsLoaded: false,
  schoolApplicationSetup: null,
  gameReviewStatus: 'pending_review',
  gameReviewsLoaded: false,
  auditLoaded: false,
  loadingTab: null,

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
  membershipSyncTeacherId: null,
  membershipSyncAttempts: 0,
  membershipSyncBusy: false,
  membershipModalError: null,
  membershipModalSuccess: null,

  activeModal: null,
  modalData: null,
};

const appContainer = document.getElementById('app') as HTMLElement;
installRowMenus();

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

// When each list was last fetched. Moving between rooms skips the server while every list the
// room shows is younger than LIST_FRESH_MS. Any other refresh (after a change, a filter, login)
// forgets these times first, so it always fetches.
type ListKey = 'shared' | 'invites' | 'audit' | 'apps' | 'games' | 'homeCounts';
const LIST_FRESH_MS = 60_000;
const ROOM_LISTS: Record<AppState['activeTab'], ListKey[]> = {
  home: ['shared', 'invites', 'homeCounts'],
  schools: ['shared'],
  invites: ['shared', 'invites'],
  join_requests: ['shared'],
  school_applications: ['apps'],
  game_reviews: ['games'],
  audit: ['audit'],
};
const listFetchedAt = new Map<ListKey, number>();
let listGeneration = 0;

function roomDataIsFresh(tab: AppState['activeTab']): boolean {
  const now = Date.now();
  return ROOM_LISTS[tab].every((key) => now - (listFetchedAt.get(key) ?? -Infinity) < LIST_FRESH_MS);
}

// mode 'switch': only from showTab. Anything else is 'full' and drops the remembered times.
async function refreshData(mode: 'full' | 'switch' = 'full') {
  if (!state.admin) return;
  if (mode === 'full') {
    listFetchedAt.clear();
    listGeneration += 1;
  }
  const generation = listGeneration;
  const fetched: ListKey[] = [];

  try {
    // The lists do not depend on each other, so they load at the same time.
    // Only the invite list waits when no school is selected yet.
    const invitesSchoolId = state.selectedSchoolId;
    // The home view shows how many applications and games wait, so it asks for
    // those two pending lists too. A failed count request only keeps the old number.
    const onHome = state.activeTab === 'home';
    const [schoolRes, reqRes, audRes, invRes, homeApps, homeGames] = await Promise.all([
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
      onHome && canReadSchools() ? fetchSchoolApplications('pending').catch(() => null) : Promise.resolve(null),
      onHome && canReviewGames() ? fetchGameReviews('pending_review').catch(() => null) : Promise.resolve(null),
    ]);

    state.schools = schoolRes.schools;
    state.joinRequests = reqRes.requests;
    state.pendingRequestsCount = reqRes.pending_count;
    fetched.push('shared');
    if (audRes) fetched.push('audit');
    if (onHome && (homeApps || !canReadSchools()) && (homeGames || !canReviewGames())) fetched.push('homeCounts');
    if (audRes) {
      state.auditEvents = audRes.events;
      state.auditLoaded = true;
    }
    if (homeApps) state.pendingSchoolApplicationsCount = homeApps.applications.length;
    if (homeGames) state.pendingGameReviewsCount = homeGames.submissions.length;
    if (state.activeTab === 'school_applications' && canReadSchools()) {
      state.schoolApplications = (await fetchSchoolApplications(state.schoolApplicationStatus)).applications;
      state.schoolApplicationsLoaded = true;
      fetched.push('apps');
      if (state.schoolApplicationStatus === 'pending') {
        state.pendingSchoolApplicationsCount = state.schoolApplications.length;
      }
    }
    if (state.activeTab === 'game_reviews' && canReviewGames()) {
      state.gameReviews = (await fetchGameReviews(state.gameReviewStatus)).submissions;
      state.gameReviewsLoaded = true;
      fetched.push('games');
      if (state.gameReviewStatus === 'pending_review') {
        state.pendingGameReviewsCount = state.gameReviews.length;
      }
    }

    if (!state.selectedSchoolId && state.schools.length > 0) {
      state.selectedSchoolId = state.schools[0].school_id;
    }
    if (state.selectedSchoolId && state.selectedSchoolId === invitesSchoolId && invRes) {
      state.invites = invRes.invites;
    } else if (state.selectedSchoolId) {
      state.invites = (await fetchInvitesForSchool(state.selectedSchoolId)).invites;
    }
    fetched.push('invites');
    // A change made while this was loading has already marked everything old: keep it that way.
    if (generation === listGeneration) {
      const now = Date.now();
      fetched.forEach((key) => listFetchedAt.set(key, now));
    }
    state.loadError = null;
  } catch (err: any) {
    console.error('Data refresh error:', err);
    state.loadError = `${err.message || '목록을 불러오지 못했습니다.'} 지금 보이는 목록은 예전 내용일 수 있습니다.`;
  }
}

// True while the user is typing or has a dialog open, so a background
// refresh must not redraw the page under them.
function userIsEditing(): boolean {
  const active = document.activeElement;
  if (active && appContainer.contains(active) && active.matches('input, textarea, select')) return true;
  if (confirmIsOpen() || hasOpenRowMenu()) return true;
  return !!appContainer.querySelector('.modal-backdrop, dialog[open]');
}

// Lists fetched only on their own room. Until the first answer the room shows "loading", not "empty".
function listLoaded(tab: AppState['activeTab']): boolean {
  if (tab === 'audit') return state.auditLoaded;
  if (tab === 'game_reviews') return state.gameReviewsLoaded;
  if (tab === 'school_applications') return state.schoolApplicationsLoaded;
  return true;
}

// What an empty list says: why it is empty and, when there is one, the next thing to do.
interface EmptyContent {
  title: string;
  hint?: string;
  // data-empty-action value: "click:<element id>" or one of the reset actions in attachEmptyActions.
  action?: { label: string; value: string };
}

function emptyStateInner(content: EmptyContent): string {
  return `<p class="empty-title">${escapeHtml(content.title)}</p>`
    + (content.hint ? `<p class="empty-hint">${escapeHtml(content.hint)}</p>` : '')
    + (content.action ? `<button type="button" class="btn btn-secondary btn-sm" data-empty-action="${escapeHtml(content.action.value)}">${escapeHtml(content.action.label)}</button>` : '');
}

function emptyCell(colspan: number, content: EmptyContent): string {
  return `<tr><td colspan="${colspan}" class="empty-state">${emptyStateInner(content)}</td></tr>`;
}

// The table row shown when a list has no rows: loading, failed to load, or really empty.
function emptyRow(tab: AppState['activeTab'], colspan: number, empty: EmptyContent): string {
  if (state.loadingTab === tab) {
    return `<tr><td colspan="${colspan}" class="empty-state is-loading" role="status">목록을 불러오는 중입니다…</td></tr>`;
  }
  if (!listLoaded(tab)) {
    return `<tr><td colspan="${colspan}" class="empty-state">목록을 불러오지 못했습니다. <button type="button" class="btn btn-secondary btn-sm btn-retry-list">다시 불러오기</button></td></tr>`;
  }
  return emptyCell(colspan, empty);
}

// Buttons inside empty lists.
function attachEmptyActions() {
  document.querySelectorAll<HTMLButtonElement>('[data-empty-action]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const value = btn.dataset.emptyAction || '';
      if (value.startsWith('click:')) {
        document.getElementById(value.slice(6))?.click();
        return;
      }
      if (value === 'members-all') {
        state.schoolMembersFilterState = '';
        if (state.selectedMemberSchool) await loadSchoolMembers(state.selectedMemberSchool.school_id);
        return;
      }
      if (value === 'schools-all') { state.schoolSearch = ''; state.schoolStatusFilter = ''; }
      if (value === 'requests-all') { state.requestSchoolFilter = ''; state.requestStatusFilter = ''; }
      if (value === 'apps-pending') { state.schoolApplicationStatus = 'pending'; state.schoolApplicationSetup = null; }
      if (value === 'games-pending') state.gameReviewStatus = 'pending_review';
      if (value === 'audit-all') state.auditActionFilter = '';
      await refreshData();
      render();
    });
  });
}

// Switch views at once: the new room is drawn right away (with "loading" in a list that was never
// fetched), then the data is refreshed and the room drawn again. Lists fetched less than a minute
// ago are not fetched again.
async function showTab(tab: AppState['activeTab']) {
  state.activeTab = tab;
  state.errorMessage = null;
  state.loadError = null;
  const firstVisit = !listLoaded(tab);
  if (firstVisit) state.loadingTab = tab;
  stageGo(tab);
  render();
  // A new room starts at its top (in 2D the page scrolls; in 3D the paper is redrawn).
  if (!document.body.classList.contains('room-3d')) window.scrollTo(0, 0);
  if (!firstVisit && roomDataIsFresh(tab)) return;
  await refreshData('switch');
  if (state.loadingTab === tab) state.loadingTab = null;
  if (state.activeTab === tab && (firstVisit || !userIsEditing() || state.loadError)) render();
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
    stageStop();
    appContainer.innerHTML = `
      <div class="loading-screen">
        <div class="spinner"></div>
        <p>생각쑥쑥 관리실을 준비하는 중입니다...</p>
      </div>
    `;
    return;
  }

  if (!state.admin) {
    stageStop();
    renderLogin();
  } else {
    renderDashboard();
  }
  attachNoticeDialogEvents();
  syncStickyOffsets();
  syncMoreBelow();
}

// 3D paper: while more of the list is below, its bottom edge fades out with a small "아래로 더 보기"
// (style.css), so the row cut by the edge reads as "there is more" and not as a broken layout.
let moreBelowObserver: ResizeObserver | null = null;
function syncMoreBelow() {
  moreBelowObserver?.disconnect();
  moreBelowObserver = null;
  const panel = document.getElementById('tab-content');
  if (!panel) return;
  const update = () => {
    const more = document.body.classList.contains('room-3d')
      && panel.scrollHeight - panel.scrollTop - panel.clientHeight > 4;
    panel.classList.toggle('more-below', more);
  };
  if (!panel.dataset.moreBelow) {
    panel.dataset.moreBelow = '1';
    panel.addEventListener('scroll', update, { passive: true });
  }
  update();
  if (typeof ResizeObserver !== 'undefined') {
    moreBelowObserver = new ResizeObserver(update);
    moreBelowObserver.observe(panel);
    for (const child of Array.from(panel.children)) moreBelowObserver.observe(child);
  }
}

// The filter row and the table's header row stay at the top of the paper while a long list
// scrolls (style.css, "찾기·거르기 줄"). Where they stop depends on what scrolls: the paper itself
// in the 3D room (top edge), the page in 2D (under the fixed header). The header row stops under
// the filter row, whose height changes when it wraps on a narrow paper, so both are measured.
let stickyObserver: ResizeObserver | null = null;
function syncStickyOffsets() {
  stickyObserver?.disconnect();
  stickyObserver = null;
  const panel = document.getElementById('tab-content');
  if (!panel) return;
  const bar = panel.querySelector<HTMLElement>(':scope > .action-bar');
  const nav = document.querySelector<HTMLElement>('.navbar');
  const update = () => {
    // 3D: the paper scrolls, and a sticky box stops below the paper's padding, so pull it up by
    // that padding to sit on the paper's top edge (no rows peeking above it).
    const top = document.body.classList.contains('room-3d')
      ? -parseFloat(getComputedStyle(panel).paddingTop || '0')
      : (nav?.offsetHeight ?? 0);
    // Only a one-line filter row stays put; a stacked one (phone) would cover half the paper.
    const compact = !!bar && bar.offsetHeight <= 80;
    panel.classList.toggle('sticky-bar', compact);
    panel.style.setProperty('--sticky-top', `${top}px`);
    panel.style.setProperty('--action-bar-h', `${compact && bar ? bar.offsetHeight : 0}px`);
  };
  update();
  if (typeof ResizeObserver !== 'undefined') {
    stickyObserver = new ResizeObserver(update);
    if (bar) stickyObserver.observe(bar);
    if (nav) stickyObserver.observe(nav);
  }
}

// Results of what the operator just did, always in the same place and shape: a strip at the top of
// the area they are working in (the room's paper, or the open dialog). Green = done, red = not done.
// Only "log in again" keeps its own window, because nothing else can be done until then.
function noticeBarHtml(): string {
  const error = state.errorMessage || state.loadError;
  if (error) {
    const retry = !state.errorMessage && state.loadError
      ? '<button type="button" class="btn btn-secondary btn-sm btn-retry-list">다시 불러오기</button>' : '';
    return `<div class="alert alert-danger notice-bar" role="alert"><span>${escapeHtml(error)}</span><span class="notice-actions">${retry}<button type="button" class="btn btn-secondary btn-sm btn-clear-notice">닫기</button></span></div>`;
  }
  if (state.infoMessage) {
    return `<div class="alert alert-info notice-bar" role="status"><span>${escapeHtml(state.infoMessage)}</span><span class="notice-actions"><button type="button" class="btn btn-secondary btn-sm btn-clear-notice">닫기</button></span></div>`;
  }
  return '';
}

function renderNoticeDialog(): string {
  // Before login the error has no room to sit in, so it keeps the window.
  const message = state.reauthMessage || (state.admin ? null : state.errorMessage);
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

  const envBadge = envBadgeHtml();

  appContainer.innerHTML = `
    <div class="auth-shell">
      <div class="auth-topbar">
        <span class="auth-brand">생각쑥쑥 관리실</span>
        ${themeToggleHtml()}
      </div>
      <div class="auth-container">
        <div class="auth-card">
          <div class="auth-header">
            <h1>생각쑥쑥 관리실 ${envBadge}</h1>
            <p>학교·가입 요청·초대 코드를 관리하는 운영자 전용 화면</p>
          </div>
          ${alertHtml}
          <form id="login-form" class="auth-form">
            <div class="form-group">
              <label for="email">관리자 이메일</label>
              <input type="email" id="email" required placeholder="이메일 주소" ${state.loginEmail ? '' : 'autofocus'} autocomplete="username" value="${escapeHtml(state.loginEmail)}" />
            </div>
            <div class="form-group">
              <label for="password">비밀번호</label>
              <input type="password" id="password" required placeholder="비밀번호를 입력하세요" ${state.loginEmail ? 'autofocus' : ''} autocomplete="current-password" />
            </div>
            <button type="submit" id="submit-btn" class="btn btn-primary">
              관리자 로그인
            </button>
          </form>
          <p><a class="auth-link" href="https://schoolclassscorecheck.web.app/email-verification.html" target="_blank" rel="noopener noreferrer">이메일 인증 메일 보내기 / 재전송</a></p>
          <p>이메일 인증은 관리자 권한 등록 전에도 진행할 수 있습니다. 새 창에서 본인 계정을 확인하며, 관리자 권한은 운영자가 별도로 등록합니다.</p>
        </div>
      </div>
    </div>
    ${renderNoticeDialog()}
  `;

  bindThemeToggle();

  const form = document.getElementById('login-form') as HTMLFormElement;
  const submitBtn = document.getElementById('submit-btn') as HTMLButtonElement;
  if (state.loginEmail) (document.getElementById('password') as HTMLInputElement).focus();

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
      state.loginEmail = '';
      state.reauthMessage = null;
      state.errorMessage = null;
      await refreshData();
      render();
    } catch (err: any) {
      console.error('Login error:', err);
      state.loginError = loginErrorText(err);
      state.loginEmail = emailInput.value.trim();
      render();
    }
  });
}

interface TabDef {
  id: AppState['activeTab'];
  label: string;
  count: number;
  show: boolean;
}

// The order here is the order of the bottom room strip (and, later, of the walls).
function tabDefinitions(): TabDef[] {
  return [
    { id: 'home', label: '홈', count: 0, show: true },
    { id: 'join_requests', label: '가입 요청', count: state.pendingRequestsCount, show: true },
    { id: 'school_applications', label: '학교 신청', count: state.pendingSchoolApplicationsCount, show: canReadSchools() },
    { id: 'game_reviews', label: '게임 검토', count: state.pendingGameReviewsCount, show: canReviewGames() },
    { id: 'schools', label: '학교', count: 0, show: true },
    { id: 'invites', label: '초대 코드', count: 0, show: true },
    { id: 'audit', label: '감사 이력', count: 0, show: true },
  ];
}

// Only what this operator can act on. Teacher join requests are decided by school admins,
// and school applications need write permission; both still show on their own boards.
function pendingTotal(): number {
  return (canWriteSchools() ? state.pendingSchoolApplicationsCount : 0)
    + (canReviewGames() ? state.pendingGameReviewsCount : 0);
}

// The school the invite-code numbers belong to (the one picked in the invite room).
function inviteSchoolName(): string {
  return state.schools.find((school) => school.school_id === state.selectedSchoolId)?.name ?? '';
}

const SPROUT_ICON = `<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
  <path d="M4 25h24"/><path d="M8 25a8 8 0 0 1 16 0"/><path d="M16 21v-7"/>
  <path d="M16 15c-4 0-6.5-2.5-6.5-6 3.6 0 6.5 2.2 6.5 6Z" fill="currentColor" fill-opacity=".18"/>
  <path d="M16 13.5c0-3.6 2.5-6.5 6.8-6.5 0 3.8-2.8 6.5-6.8 6.5Z" fill="currentColor" fill-opacity=".18"/>
</svg>`;

const LOGOUT_ICON = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 17l5-5-5-5M15 12H3"/></svg>`;

// "시험 서버" / "로컬" badge. The production console shows none.
function envBadgeHtml(): string {
  const env = state.health?.app_env;
  if (!env || env === 'production') return '';
  return `<span class="env">${env === 'development' ? '로컬' : '시험 서버'}</span>`;
}

function renderDashboard() {
  if (!state.admin) return;

  const safeEmail = escapeHtml(state.admin.email);

  // On the home wall there is no paper: the strip floats under the top bar there.
  const notice = noticeBarHtml();
  const floatingNotice = state.activeTab === 'home' && !state.activeModal ? notice : '';
  const paperNotice = state.activeTab !== 'home' && !state.activeModal ? notice : '';

  const tabsHtml = tabDefinitions().filter((tab) => tab.show).map((tab) => {
    const active = state.activeTab === tab.id;
    const ariaLabel = tab.count > 0 ? `${tab.label}, ${tab.count}건 대기` : tab.label;
    return `<button type="button" class="tab-btn ${active ? 'active' : ''}" data-tab="${tab.id}" role="tab" aria-selected="${active}" aria-controls="tab-content" aria-label="${escapeHtml(ariaLabel)}" tabindex="${active ? 0 : -1}">${tab.label}${tab.count > 0 ? ` <span class="count" aria-hidden="true">${tab.count}</span>` : ''}</button>`;
  }).join('');

  // Re-drawing the page must not drop keyboard focus from the room strip.
  const focused = document.activeElement instanceof HTMLElement ? document.activeElement.closest('.tab-btn') : null;
  const focusedTab = focused?.getAttribute('data-tab') || null;

  appContainer.innerHTML = `
    <header class="navbar">
      <div class="brand">
        ${SPROUT_ICON}
        <h1 class="brand-title">생각쑥쑥 관리실</h1>
      </div>
      <div class="nav-user">
        ${envBadgeHtml()}
        <span class="user-email" title="${safeEmail}">${safeEmail}</span>
        ${themeToggleHtml()}
        <button id="logout-btn" class="btn btn-secondary" type="button" aria-label="로그아웃">${LOGOUT_ICON}<span class="logout-label">로그아웃</span></button>
      </div>
    </header>

    <main class="dashboard-main">
      ${floatingNotice}
      <div id="tab-content" class="wall-panel" role="tabpanel" data-room="${state.activeTab}">
        ${paperNotice}
        ${renderTabContent()}
      </div>
    </main>

    <nav class="tab-nav" role="tablist" aria-label="관리실 방 고르기">
      ${tabsHtml}
    </nav>

    ${renderModalContent()}
    ${renderNoticeDialog()}
  `;

  if (state.activeModal && notice) {
    document.querySelector('.modal-dialog .modal-body')?.insertAdjacentHTML('afterbegin', notice);
  }
  attachDashboardEvents();
  bindThemeToggle();
  attachTabNavEvents();
  if (focusedTab) {
    document.querySelector<HTMLElement>(`.tab-btn[data-tab="${focusedTab}"]`)?.focus({ preventScroll: true });
  }
  document.querySelector<HTMLElement>('.tab-btn.active')?.scrollIntoView({ inline: 'center', block: 'nearest' });
  connectRoom();
}

// Start the 3D room (when the browser can show it) and keep it in step with the screen.
function connectRoom() {
  void stageStart({
    currentRoom: () => state.activeTab,
    canReadSchools,
    canReviewGames,
    counts: () => ({
      join_requests: state.pendingRequestsCount,
      school_applications: state.pendingSchoolApplicationsCount,
      game_reviews: state.pendingGameReviewsCount,
      schools: state.schools.length,
      invites: state.invites.filter((invite) => invite.status === 'active').length,
      inviteSchool: inviteSchoolName(),
      schoolApplicationsNote: canWriteSchools() ? '' : '보기만 할 수 있음',
    }),
    pick: (room) => { void showTab(room); },
    isBlocked: () => confirmIsOpen() || hasOpenRowMenu()
      || !!document.querySelector('.modal-backdrop, dialog[open]'),
  });
  stageSync();
  stageGo(state.activeTab);
}

// Roving tabindex: the strip is one tab stop; left/right/Home/End move between rooms.
function attachTabNavEvents() {
  const nav = document.querySelector<HTMLElement>('.tab-nav');
  if (!nav) return;
  nav.addEventListener('keydown', (event) => {
    const keys = ['ArrowLeft', 'ArrowRight', 'Home', 'End'];
    if (!keys.includes(event.key)) return;
    const tabs = Array.from(nav.querySelectorAll<HTMLButtonElement>('.tab-btn'));
    const index = tabs.indexOf(document.activeElement as HTMLButtonElement);
    if (index < 0) return;
    event.preventDefault();
    let next = index;
    if (event.key === 'ArrowLeft') next = (index - 1 + tabs.length) % tabs.length;
    else if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
    else if (event.key === 'Home') next = 0;
    else next = tabs.length - 1;
    tabs.forEach((tab, i) => { tab.tabIndex = i === next ? 0 : -1; });
    tabs[next].focus();
    tabs[next].scrollIntoView({ inline: 'center', block: 'nearest' });
  });
}

function roomHead(title: string, description: string, actionHtml = ''): string {
  return `
    <div class="room-head">
      <div>
        <h2 class="room-title">${escapeHtml(title)}</h2>
        <p class="room-desc">${escapeHtml(description)}</p>
      </div>
      ${actionHtml}
    </div>`;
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

interface BoardOptions {
  tab: AppState['activeTab'];
  id?: string;
  note: string;
  name: string;
  count: number;
  unit: string;
  go: string;
  pending?: boolean;
}

// One hanging board on the home wall: the whole board is a single button.
function boardHtml(opts: BoardOptions): string {
  const clear = opts.pending && opts.count === 0;
  const classes = ['board', opts.pending ? '' : 'small', clear ? 'is-clear' : ''].filter(Boolean).join(' ');
  return `
    <button type="button" class="${classes}" data-go-tab="${opts.tab}"${opts.id ? ` id="${opts.id}"` : ''}>
      <span class="board-note">${escapeHtml(opts.note)}</span>
      <span class="board-name">${escapeHtml(opts.name)}</span>
      <span class="board-count">${opts.count}</span>
      <span class="board-unit">${clear ? '대기 없음' : escapeHtml(opts.unit)}</span>
      <span class="board-go">${escapeHtml(opts.go)} →</span>
    </button>`;
}

// The school-admin list of the dialog. A failed load is not "no admins": the dialog says it failed.
async function loadSchoolAdmins(data: { school: School; admins: SchoolAdmin[]; hasMore: boolean; loading: boolean; error: string; listFailed?: boolean }) {
  try {
    const result = await fetchSchoolAdmins(data.school.school_id);
    data.admins = result.admins; data.hasMore = result.has_more; data.listFailed = false;
  } catch (err: any) {
    data.error = err.message || '학교 관리자 목록을 불러오지 못했습니다.';
    data.listFailed = true;
  } finally {
    data.loading = false;
    if (state.modalData === data) render();
  }
}

// A message under one input (e.g. a missing reason), read out by screen readers, without a window.
function showFieldError(inputId: string, message: string) {
  const input = document.getElementById(inputId) as HTMLInputElement | null;
  if (!input) return;
  const errorId = `${inputId}-error`;
  let note = document.getElementById(errorId);
  if (!note) {
    note = document.createElement('p');
    note.id = errorId;
    note.className = 'field-error';
    note.setAttribute('role', 'alert');
    input.insertAdjacentElement('afterend', note);
  }
  note.textContent = message;
  input.setAttribute('aria-invalid', 'true');
  input.setAttribute('aria-describedby', errorId);
  input.focus();
  input.addEventListener('input', () => {
    note?.remove();
    input.removeAttribute('aria-invalid');
    input.removeAttribute('aria-describedby');
  }, { once: true });
}

// A filter box applies as soon as it changes (no separate apply button). The list is drawn
// again, so focus goes back to the same box for keyboard users.
function onFilterChange(id: string, apply: (value: string) => void) {
  const box = document.getElementById(id) as HTMLSelectElement | null;
  box?.addEventListener('change', async () => {
    apply(box.value);
    await refreshData();
    render();
    document.getElementById(id)?.focus();
  });
}

// "12월 7일 월요일 · 한낮": the word follows the light/dark screen, so it is redrawn on a theme switch.
function homeDateLine(): string {
  const today = new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', month: 'long', day: 'numeric', weekday: 'long' }).format(new Date());
  return `${today} · ${getTheme() === 'dark' ? '저녁' : '한낮'}`;
}

window.addEventListener('admin-theme-change', () => {
  const line = document.getElementById('home-date');
  if (line) line.textContent = homeDateLine();
});

function renderHomeTab(): string {

  const boards = [
    boardHtml({ tab: 'join_requests', id: 'btn-go-requests', note: '학교 관리자가 처리', name: '가입 요청', count: state.pendingRequestsCount, unit: '건 대기', go: '열어 보기', pending: true }),
    canReadSchools()
      ? boardHtml({ tab: 'school_applications', note: canWriteSchools() ? '새 학교 승인' : '보기만 할 수 있음', name: '학교 신청', count: state.pendingSchoolApplicationsCount, unit: '건 대기', go: '열어 보기', pending: true })
      : '',
    canReviewGames()
      ? boardHtml({ tab: 'game_reviews', note: '공개 전 확인', name: '게임 검토', count: state.pendingGameReviewsCount, unit: '건 대기', go: '열어 보기', pending: true })
      : '',
    boardHtml({ tab: 'schools', id: 'btn-go-schools', note: '등록 학교', name: '학교', count: state.schools.length, unit: '곳', go: '목록 보기' }),
    state.selectedSchoolId
      ? boardHtml({
        tab: 'invites',
        note: `${inviteSchoolName()} 사용 중`,
        name: '초대 코드',
        count: state.invites.filter((invite) => invite.status === 'active').length,
        unit: '개',
        go: '코드 보기',
      })
      : '',
  ].join('');

  return `
    <div class="home-overlay">
      <p class="eyebrow" id="home-date">${escapeHtml(homeDateLine())}</p>
      <h2 class="home-headline">처리할 일 ${pendingTotal()}건</h2>
    </div>
    <div class="card-grid">${boards}</div>
  `;
}

function renderSchoolsTab(): string {
  const closedCount = state.schools.filter((school) => school.status === 'enrollment_closed').length;
  const rows = state.schools.map((school) => {
    let statusBadge = `<span class="badge badge-active">정상 운영</span>`;
    if (school.status === 'enrollment_closed') {
      statusBadge = `<span class="badge badge-closed">가입 일시 중단</span>`;
    } else if (school.status === 'archived') {
      statusBadge = `<span class="badge badge-archived">보관됨</span>`;
    }

    return `
      <tr>
        <td><strong>${escapeHtml(school.name)}</strong></td>
        <td data-label="지역">${escapeHtml(school.region)}</td>
        <td data-label="기관 코드">${escapeHtml(school.institution_code || '-')}</td>
        <td data-label="상태">${statusBadge}</td>
        <td class="col-revision">rev ${school.revision}</td>
        <td data-label="등록일" class="nowrap"><small>${escapeHtml(shortDate(school.created_at))}</small></td>
        <td>
          <div class="actions">
            <button class="btn btn-secondary btn-sm btn-school-invites" data-id="${escapeHtml(school.school_id)}">초대 코드</button>
            ${rowMenu(school.name, [
              { label: '정보 수정', className: 'btn-edit-school', attrs: { 'data-id': school.school_id } },
              { label: '소속 교사', className: 'btn-school-members', attrs: { 'data-id': school.school_id } },
              ...(state.admin?.permissions.includes('schools.write')
                ? [{ label: '학교 관리자', className: 'btn-school-admins', attrs: { 'data-id': school.school_id } }] : []),
            ], '관리')}
          </div>
        </td>
      </tr>
    `;
  }).join('');

  return `
    ${roomHead('학교', `등록된 학교 ${state.schools.length}곳 · 가입 일시 중단 ${closedCount}곳`,
      '<button class="btn btn-primary btn-sm" id="btn-open-create-school">새 학교 등록</button>')}

    <div class="action-bar">
      <div class="filter-group">
        <input type="text" id="school-search-input" class="search-input" placeholder="학교명, 지역 검색..." aria-label="학교 찾기" value="${escapeHtml(state.schoolSearch)}" />
        <select id="school-status-select" class="select-input" aria-label="상태">
          <option value="">전체 상태</option>
          <option value="active" ${state.schoolStatusFilter === 'active' ? 'selected' : ''}>정상 운영</option>
          <option value="enrollment_closed" ${state.schoolStatusFilter === 'enrollment_closed' ? 'selected' : ''}>가입 일시 중단</option>
          <option value="archived" ${state.schoolStatusFilter === 'archived' ? 'selected' : ''}>보관됨</option>
        </select>
        <button class="btn btn-secondary btn-sm" id="btn-school-search">검색</button>
      </div>
    </div>

    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr>
            <th>학교명</th>
            <th>지역 / 관할</th>
            <th>기관 코드</th>
            <th>가입 상태</th>
            <th class="col-revision">버전</th>
            <th>등록일</th>
            <th class="col-actions">작업</th>
          </tr>
        </thead>
        <tbody>
          ${rows.length > 0 ? rows : emptyCell(7, state.schoolSearch || state.schoolStatusFilter
            ? { title: '조건에 맞는 학교가 없습니다.', hint: '학교 이름이나 지역의 일부만 넣어도 찾을 수 있습니다.', action: { label: '조건 지우고 모두 보기', value: 'schools-all' } }
            : { title: '아직 등록된 학교가 없습니다.', hint: '학교 신청을 승인하면 학교가 생깁니다. 직접 등록할 수도 있습니다.', action: canWriteSchools() ? { label: '새 학교 등록', value: 'click:btn-open-create-school' } : undefined })}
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
        <td><strong>제${inv.generation}세대</strong><br/><small class="mono">${escapeHtml(inv.invite_id)}</small></td>
        <td data-label="상태">${statusBadge}</td>
        <td data-label="사용량">
          <strong>${inv.successful_uses + inv.reserved_uses} / ${inv.max_uses}</strong>
          <br/><small>가입 완료 ${inv.successful_uses}명 · 진행 중 ${inv.reserved_uses}명 · 남은 자리 ${remaining}명</small>
        </td>
        <td data-label="만료일" class="nowrap"><small>${escapeHtml(shortDate(inv.expires_at))}</small></td>
        <td data-label="메모">${escapeHtml(inv.memo || '-')}</td>
        <td>
          <div class="actions">
          ${!isRevoked ? `
            <button class="btn btn-ghost-danger btn-sm btn-revoke-invite" data-id="${escapeHtml(inv.invite_id)}" data-rev="${inv.revision}">폐기</button>
            ${rowMenu(`제${inv.generation}세대 초대 코드`, [
              { label: '코드 회전', className: 'btn-rotate-invite', attrs: { 'data-id': inv.invite_id, 'data-rev': String(inv.revision) } },
            ])}
          ` : '<small>종료됨</small>'}
          </div>
        </td>
      </tr>
    `;
  }).join('');

  const canIssue = selectedSchool && selectedSchool.status !== 'archived';

  return `
    ${roomHead('초대 코드', '교사가 가입할 때 넣는 학교별 코드입니다. 원문은 만들 때 한 번만 보여 줍니다.',
      canIssue ? '<button class="btn btn-primary btn-sm" id="btn-open-issue-invite">새 초대 코드 발급</button>' : '')}

    <div class="action-bar">
      <div class="filter-group">
        <label class="filter-label" for="invite-school-select">대상 학교 선택:</label>
        <select id="invite-school-select" class="select-input">
          ${schoolOptions.length > 0 ? schoolOptions : '<option value="">학교를 먼저 등록하세요</option>'}
        </select>
      </div>
    </div>

    ${state.oneTimeSecretCode ? `
      <div class="alert alert-secret" role="status">
        <h4>${escapeHtml(state.oneTimeSecretCode.title)}</h4>
        <p>이 코드는 <strong>지금 한 번만</strong> 보여 드립니다. 서버에는 코드를 알아볼 수 없는 형태로만 저장되어 이 안내를 닫으면 다시 볼 수 없습니다. 지금 복사해서 교사에게 안전하게 전달하세요.</p>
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
            <th class="col-actions">작업</th>
          </tr>
        </thead>
        <tbody>
          ${inviteRows.length > 0 ? inviteRows : emptyCell(6, !selectedSchool
            ? { title: '학교를 먼저 등록하세요.', hint: '초대 코드는 학교마다 만듭니다.' }
            : { title: '이 학교에는 초대 코드가 없습니다.', hint: '교사는 초대 코드를 넣어야 이 학교로 가입할 수 있습니다.', action: canIssue ? { label: '새 초대 코드 발급', value: 'click:btn-open-issue-invite' } : undefined })}
        </tbody>
      </table>
    </div>
  `;
}

function joinStatusBadge(status: string): string {
  const [label, cls] = joinStatusLabel(status);
  return `<span class="badge ${cls}">${escapeHtml(label)}</span>`;
}

function renderJoinRequestsTab(): string {
  const schoolOptions = state.schools.map((s) => {
    return `<option value="${escapeHtml(s.school_id)}" ${s.school_id === state.requestSchoolFilter ? 'selected' : ''}>
      ${escapeHtml(s.name)}
    </option>`;
  }).join('');

  const rows = state.joinRequests.map((req) => {
    const statusBadge = joinStatusBadge(req.status);

    return `
      <tr>
        <td><strong>${escapeHtml(req.name)}</strong></td>
        <td data-label="이메일">${escapeHtml(req.email)}</td>
        <td data-label="학교">${escapeHtml(req.school_name || req.school_id)}</td>
        <td data-label="상태">${statusBadge}</td>
        <td data-label="사용 코드">제${req.invite_generation}세대</td>
        <td data-label="신청 일시" class="nowrap"><small>${escapeHtml(shortDateTime(req.created_at))}</small></td>
        <td>
          <div class="actions">
            <button class="btn btn-secondary btn-sm btn-review-request" data-id="${escapeHtml(req.request_id)}">자세히 보기</button>
          </div>
        </td>
      </tr>
    `;
  }).join('');

  const waiting = state.pendingRequestsCount > 0
    ? `초대 코드로 들어온 교사 가입 요청 ${state.pendingRequestsCount}건이 기다리고 있습니다.`
    : '초대 코드로 들어온 교사 가입 요청입니다. 기다리는 요청이 없습니다.';

  return `
    ${roomHead('가입 요청', waiting)}

    <div class="action-bar">
      <div class="filter-group">
        <select id="req-school-select" class="select-input" aria-label="학교">
          <option value="">모든 학교</option>
          ${schoolOptions}
        </select>
        <select id="req-status-select" class="select-input" aria-label="상태">
          <option value="">전체 상태</option>
          <option value="pending" ${state.requestStatusFilter === 'pending' ? 'selected' : ''}>대기 중 (${state.pendingRequestsCount})</option>
          <option value="approved" ${state.requestStatusFilter === 'approved' ? 'selected' : ''}>승인됨</option>
          <option value="rejected" ${state.requestStatusFilter === 'rejected' ? 'selected' : ''}>반려됨</option>
          <option value="revoked" ${state.requestStatusFilter === 'revoked' ? 'selected' : ''}>승인 취소됨</option>
          <option value="completed" ${state.requestStatusFilter === 'completed' ? 'selected' : ''}>가입 완료</option>
        </select>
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
            <th class="col-actions">작업</th>
          </tr>
        </thead>
        <tbody>
          ${rows.length > 0 ? rows : emptyCell(7, state.requestSchoolFilter || state.requestStatusFilter
            ? { title: '이 조건의 가입 요청이 없습니다.', action: { label: '모든 요청 보기', value: 'requests-all' } }
            : { title: '아직 가입 요청이 없습니다.', hint: '교사가 초대 코드로 가입을 신청하면 여기에 나타납니다. 승인·반려는 각 학교 관리자가 합니다.' })}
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
    return `
      <tr>
        <td><strong>${escapeHtml(app.school_name)}</strong><br /><small>${escapeHtml(app.region)}${app.institution_code ? ` · ${escapeHtml(app.institution_code)}` : ''}</small></td>
        <td data-label="신청자">${escapeHtml(app.applicant_name)}<br /><small>${escapeHtml(app.applicant_email)}</small></td>
        <td data-label="상태"><span class="badge ${cls}">${escapeHtml(label)}</span>${app.school_id && app.status === 'pending' ? '<br /><small>학교 생성됨 · 관리자 발급 재시도 필요</small>' : ''}${app.public_reason ? `<br /><small>사유: ${escapeHtml(app.public_reason)}</small>` : ''}</td>
        <td data-label="신청 일시" class="nowrap"><small>${escapeHtml(shortDateTime(app.created_at))}</small></td>
        <td>
          ${pending ? `
            <div class="actions">
              <button class="btn btn-primary btn-sm btn-school-app-approve" data-id="${escapeHtml(app.application_id)}">승인</button>
              ${app.school_id ? '' : rowMenu(`${app.school_name} 신청`, [
                { label: '반려', className: 'btn-school-app-reject', attrs: { 'data-id': app.application_id } },
              ])}
            </div>
          ` : ''}
        </td>
      </tr>`;
  }).join('');
  const option = (value: string, label: string) =>
    `<option value="${value}" ${state.schoolApplicationStatus === value ? 'selected' : ''}>${label}</option>`;
  const setup = state.schoolApplicationSetup;
  return `
    ${roomHead('학교 신청', '학교가 보낸 이용 신청입니다. 승인하면 학교가 만들어지고, 신청자가 학교 관리자가 되어 설정 메일을 받습니다.')}

    <div class="action-bar">
      <div class="filter-group">
        <select id="school-app-status" class="select-input" aria-label="신청 상태">
          ${option('pending', '검토 대기')}
          ${option('approved', '승인됨')}
          ${option('rejected', '반려됨')}
        </select>
      </div>
    </div>
    ${setup ? `
      <div class="alert alert-info" role="status">
        <p><strong>${escapeHtml(setup.school)} 학교를 승인했습니다.</strong> 학교 관리자 비밀번호 설정 링크입니다. ${setup.emailed
          ? '신청자에게 설정 메일을 보냈습니다. 메일이 오지 않았다고 하면 이 링크를 안전하게 전달해 주세요.'
          : '설정 메일을 보내지 못했으니 신청자에게 안전하게 전달해 주세요.'} 화면을 벗어나면 다시 볼 수 없습니다.</p>
        <textarea id="school-app-setup-url" class="setup-url" readonly rows="3">${escapeHtml(setup.url)}</textarea>
        <button type="button" class="btn btn-secondary btn-sm btn-copy-text" data-copy-from="school-app-setup-url">링크 복사</button>
      </div>` : ''}
    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr><th>학교</th><th>신청자(학교 관리자)</th><th>상태</th><th>신청 일시</th><th class="col-actions">작업</th></tr>
        </thead>
        <tbody>
          ${rows || emptyRow('school_applications', 5, state.schoolApplicationStatus === 'pending'
            ? { title: '검토할 학교 신청이 없습니다.', hint: '학교가 생각쑥쑥 홈에서 이용 신청을 보내면 여기에 나타납니다.' }
            : { title: '이 상태의 학교 신청이 없습니다.', action: { label: '검토 대기 보기', value: 'apps-pending' } })}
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
        <td data-label="버전">${escapeHtml(game.version)}</td>
        <td data-label="상태">${gameStatusBadge(game.status)}</td>
        <td data-label="공개 범위">${escapeHtml(gameVisibilityText(game))}</td>
        <td data-label="설치판"><small>${escapeHtml(gameCompatText(game))}</small></td>
        <td data-label="제출 일시" class="nowrap"><small>${escapeHtml(shortDateTime(game.created_at))}</small></td>
        <td>
          <div class="actions">
            <button class="btn btn-secondary btn-sm btn-review-game" data-id="${escapeHtml(game.id)}">살펴보기</button>
          </div>
        </td>
      </tr>`).join('');
  const option = (value: string, label: string) =>
    `<option value="${value}" ${state.gameReviewStatus === value ? 'selected' : ''}>${label}</option>`;
  return `
    ${roomHead('게임 검토', '교사가 온라인에 제출한 정적 게임입니다. "마켓 공개"로 제출된 게임은 승인하면 바로 마켓플레이스에 게시됩니다.')}

    <div class="action-bar">
      <div class="filter-group">
        <select id="game-review-status" class="select-input" aria-label="검토 상태">
          ${option('pending_review', '검토 대기')}
          ${option('approved', '승인됨')}
          ${option('rejected', '거절됨')}
        </select>
      </div>
    </div>
    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr><th>게임</th><th>버전</th><th>상태</th><th>공개 범위</th><th>설치판 호환</th><th>제출 일시</th><th class="col-actions">작업</th></tr>
        </thead>
        <tbody>
          ${rows || emptyRow('game_reviews', 7, state.gameReviewStatus === 'pending_review'
            ? { title: '검토할 게임이 없습니다.', hint: '교사가 게임을 마켓에 내면 여기에 나타납니다.' }
            : { title: '이 상태의 게임이 없습니다.', action: { label: '검토 대기 보기', value: 'games-pending' } })}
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
          <div class="detail-box">
            <div>게임: <strong>${escapeHtml(game.title)}</strong> (버전 ${escapeHtml(game.version)})</div>
            <div>분류: ${escapeHtml(game.category || '-')}</div>
            <div>설명: ${escapeHtml(game.description || '-')}</div>
            <div>상태: ${gameStatusBadge(game.status)} · 공개 범위: ${escapeHtml(gameVisibilityText(game))}</div>
            <div>크기: ${escapeHtml(formatBytes(game.package_bytes))} · 파일 ${escapeHtml(String(game.file_count ?? '-'))}개 · 시작 파일 <code>${escapeHtml(game.entry_file || '-')}</code></div>
            <div>설치판 호환: ${escapeHtml(gameCompatText(game))}</div>
            ${game.rejection_reason ? `<div>거절 사유: ${escapeHtml(game.rejection_reason)}</div>` : ''}
            ${game.revoke_reason ? `<div>철회 사유: ${escapeHtml(game.revoke_reason)}</div>` : ''}
            ${game.package_hash ? `<details class="tech-details"><summary>기술 정보</summary><div>패키지 지문(SHA-256): <code class="hash-text">${escapeHtml(game.package_hash)}</code></div></details>` : ''}
          </div>
          ${files ? `<h4 class="sub-heading">파일 목록${pkg?.files_truncated ? ' (일부)' : ''}</h4><ul class="file-list">${files}</ul>` : ''}
          ${pkg?.entry_preview ? `<h4 class="sub-heading">시작 파일 미리보기${pkg.entry_preview_truncated ? ' (앞부분)' : ''}</h4><pre class="code-preview">${escapeHtml(pkg.entry_preview)}</pre>` : ''}
          ${isPending ? `
            <hr class="modal-divider" />
            <div class="form-group">
              <label for="game-reject-reason">거절 사유 <span class="label-hint">거절할 때만 적습니다. 교사에게 보입니다.</span></label>
              <input type="text" id="game-reject-reason" maxlength="1000" placeholder="예: 학생 개인정보가 들어 있습니다" />
            </div>
          ` : ''}
          ${isApproved ? `
            <div class="detail-box danger">
              <h4>승인 철회</h4>
              <p>마켓 게시도 함께 내려갑니다. 이미 설치한 사본은 회수되지 않습니다.</p>
              <div class="form-group">
                <label for="game-revoke-reason">철회 사유</label>
                <input type="text" id="game-revoke-reason" maxlength="1000" />
              </div>
              <button class="btn btn-danger" id="btn-game-revoke">승인 철회</button>
            </div>
          ` : ''}
        </div>
        <div class="modal-footer">
          <button type="button" class="btn btn-secondary" id="modal-close-bottom-btn">닫기</button>
          ${isPending ? `
            <button type="button" class="btn btn-ghost-danger" id="btn-game-reject">거절</button>
            <button type="button" class="btn btn-primary" id="btn-game-approve">승인</button>
          ` : ''}
        </div>
      </div>
    </div>
  `;
}

function renderAuditTab(): string {
  const schoolName = (id: string) => state.schools.find((school) => school.school_id === id)?.name;
  const rows = hideFinishedStarts(state.auditEvents).map((ev) => {
    const [resultLabel, resultClass] = auditResult(ev.result);
    const target = ev.target_type === 'school' ? schoolName(ev.target_id) : undefined;
    const summary = auditSummary(ev.before_summary, ev.after_summary, schoolName);
    const raw = JSON.stringify({ before: ev.before_summary ?? null, after: ev.after_summary ?? null }, null, 1);
    const summaryHtml = summary.lines.length
      ? `<ul class="audit-lines">${summary.lines.map((line) => `<li>${escapeHtml(line)}</li>`).join('')}</ul>`
      : '<span class="muted-small">-</span>';
    return `
      <tr>
        <td class="nowrap"><small>${escapeHtml(shortDateTime(ev.timestamp))}</small></td>
        <td data-label="동작" class="audit-action"><strong title="${escapeHtml(ev.action)}">${escapeHtml(auditActionLabel(ev.action))}</strong></td>
        <td data-label="대상">${escapeHtml(auditTargetType(ev.target_type))}${target ? ` · ${escapeHtml(target)}` : ''}<br /><small class="mono id-text">${escapeHtml(ev.target_id)}</small></td>
        <td data-label="수행자"><span class="audit-actor" title="${escapeHtml(ev.admin_uid)}">${escapeHtml(auditActor(ev.admin_uid, ev.admin_email)).replace('@', '<wbr>@')}</span></td>
        <td data-label="결과" class="nowrap"><span class="badge ${resultClass}">${escapeHtml(resultLabel)}</span></td>
        <td data-label="바뀐 내용">
          ${summaryHtml}
          ${summary.hasMore ? `<details class="tech-details"><summary>원본 기록</summary><pre class="code-preview">${escapeHtml(raw)}</pre></details>` : ''}
        </td>
      </tr>
    `;
  }).join('');

  const groups = AUDIT_ACTION_GROUPS.map((group) => `
          <optgroup label="${escapeHtml(group.group)}">
            ${group.actions.map(([value, label]) => `<option value="${escapeHtml(value)}" ${state.auditActionFilter === value ? 'selected' : ''}>${escapeHtml(label)}</option>`).join('')}
          </optgroup>`).join('');

  return `
    ${roomHead('감사 이력', '누가 언제 무엇을 바꿨는지 남은 기록입니다. 비밀번호와 코드 원문은 남기지 않습니다.')}

    <div class="action-bar">
      <div class="filter-group">
        <select id="audit-action-select" class="select-input" aria-label="관리 작업">
          <option value="">모든 관리 작업</option>
          ${groups}
        </select>
      </div>
    </div>

    <div class="table-container">
      <table class="data-table audit-table">
        <thead>
          <tr>
            <th>일시 (한국 시간)</th>
            <th>동작</th>
            <th>대상</th>
            <th>수행자</th>
            <th>결과</th>
            <th>바뀐 내용</th>
          </tr>
        </thead>
        <tbody>
          ${rows.length > 0 ? rows : emptyRow('audit', 6, state.auditActionFilter
            ? { title: '이 동작의 기록이 없습니다.', action: { label: '모든 기록 보기', value: 'audit-all' } }
            : { title: '아직 기록이 없습니다.', hint: '학교 등록, 초대 코드 발급 같은 관리 작업을 하면 여기에 남습니다.' })}
        </tbody>
      </table>
    </div>
  `;
}

function renderModalContent(): string {
  if (!state.activeModal) return '';

  if (state.activeModal === 'school_admins') {
    const data: { school: School; admins: SchoolAdmin[]; hasMore: boolean; loading: boolean; busy: boolean; error: string; setupUrl: string; setupEmailed?: boolean; listFailed?: boolean } = state.modalData;
    const rows = data.admins.map((item) => `
      <li><span class="school-admin-who"><strong>${escapeHtml(item.name)}</strong> <small>${escapeHtml(item.email)}</small></span>
        ${item.state === 'active' ? '<span class="badge badge-active">사용 중</span>' : '<span class="badge badge-archived">해제됨</span>'}
        ${item.state === 'active' && state.admin?.permissions.includes('schools.write')
          ? `<button type="button" class="btn btn-secondary btn-sm btn-deactivate-school-admin" data-id="${escapeHtml(item.admin_id)}" ${data.busy ? 'disabled' : ''}>권한 해제</button>` : ''}
      </li>`).join('');
    return `
      <div class="modal-backdrop"><div class="modal-dialog" role="dialog" aria-modal="true" aria-labelledby="modal-title">
        <div class="modal-header"><h3 id="modal-title">${escapeHtml(data.school.name)} 학교 관리자</h3><button class="modal-close" id="modal-close-btn" aria-label="닫기">&times;</button></div>
        <div class="modal-body">
          <p>학교별 학급 집계만 볼 수 있는 별도 계정입니다. 기존 교사·운영자와 다른 이메일을 사용해 주세요. 로그인 화면은 생각쑥쑥 홈 하단의 ‘학교 관리자 로그인’에서 열 수 있습니다.</p>
          ${data.setupUrl ? `<div class="alert alert-info" role="status"><p><strong>학교 관리자를 지정했습니다.</strong> ${data.setupEmailed
            ? '비밀번호 설정 메일을 관리자 이메일로 보냈습니다. 메일이 오지 않았다면 아래 링크를 안전하게 전달해 주세요.'
            : '설정 메일을 보내지 못했습니다. 아래 비밀번호 설정 링크를 해당 관리자에게 안전하게 전달해 주세요.'} 창을 닫으면 이 링크는 사라집니다.</p><textarea id="school-admin-setup-url" class="setup-url" readonly rows="3">${escapeHtml(data.setupUrl)}</textarea>
            <button type="button" class="btn btn-secondary btn-sm btn-copy-text" data-copy-from="school-admin-setup-url">링크 복사</button></div>` : ''}
          ${data.error ? `<div class="alert alert-danger" role="alert">${escapeHtml(data.error)}${data.listFailed ? ' <button type="button" class="btn btn-secondary btn-sm" id="btn-retry-school-admins">다시 불러오기</button>' : ''}</div>` : ''}
          ${data.loading ? '<p>목록을 불러오는 중입니다.</p>' : data.listFailed ? '' : `<ul class="school-admin-list">${rows || '<li>지정된 관리자가 없습니다.</li>'}</ul>`}
          ${data.hasMore ? '<p>관리자가 100명을 넘어 일부만 표시됩니다.</p>' : ''}
          ${!data.loading && !data.listFailed && data.school.status === 'active' && state.admin?.permissions.includes('schools.write') ? `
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
                <label for="edit-school-id">학교 ID (문의 대응용, 바꿀 수 없음)</label>
                <input type="text" id="edit-school-id" class="mono" value="${escapeHtml(s.school_id)}" readonly />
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
                  <option value="active" ${s.status === 'active' ? 'selected' : ''}>정상 운영</option>
                  <option value="enrollment_closed" ${s.status === 'enrollment_closed' ? 'selected' : ''}>가입 일시 중단</option>
                  <option value="archived" ${s.status === 'archived' ? 'selected' : ''}>보관됨</option>
                </select>
              </div>
            </div>
            <div class="modal-footer">
              <button type="button" class="btn btn-secondary" id="modal-cancel-btn">취소</button>
              <button type="submit" class="btn btn-primary">저장</button>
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
              <p class="note">
                이 학교 교사가 가입할 때 쓸 초대 코드를 만듭니다. 코드는 추측하기 어려운 무작위 글자로 만들어지며, 발급 직후 한 번만 보여 드립니다.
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
              <p class="warn-box">
                ⚠️ 지금 쓰는 제${inv.generation}세대 코드는 바로 폐기되고, 이 학교의 제${inv.generation + 1}세대 새 코드가 발급됩니다. 기존 코드로 이미 가입한 교사 계정은 그대로 유지됩니다.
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
            <div class="detail-box">
              <div>신청자 이름: <strong>${escapeHtml(req.name)}</strong></div>
              <div>신청자 이메일: <strong>${escapeHtml(req.email)}</strong></div>
              <div>신청 대상 학교: <strong>${escapeHtml(req.school_name || req.school_id)}</strong></div>
              <div>신청 접수 일시: ${escapeHtml(shortDateTime(req.created_at))}</div>
              <div>현재 상태: ${joinStatusBadge(req.status)}</div>
              ${req.public_reason ? `<div>공개 사유: ${escapeHtml(req.public_reason)}</div>` : ''}
            </div>

            <p class="note">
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

// Membership states in plain words (the stored values are English codes).
function memberStateBadge(value: string): string {
  if (value === 'active') return `<span class="badge badge-active">정상 소속</span>`;
  if (value === 'suspended') return `<span class="badge badge-closed">소속 중지</span>`;
  return `<span class="badge badge-archived">미배정</span>`;
}

function renderSchoolMembersModal(): string {
  const school = state.selectedMemberSchool!;
  const members = state.schoolMembers;
  const preview = state.previewMembershipLinkData;
  const previewUntil = preview
    ? shortTime(preview.expires_at)
    : '';

  const syncTeacher = state.membershipSyncTeacherId;
  const memberName = (teacherId: string) => members.find((m) => m.teacher_id === teacherId)?.display_name || teacherId;
  const memberRows = members.map((m) => {
    const notSynced = syncTeacher === m.teacher_id;
    const who = m.display_name || m.teacher_id;
    const syncButton = notSynced
      ? `<button type="button" class="btn btn-primary btn-sm btn-resync-member" data-teacher-id="${escapeHtml(m.teacher_id)}" aria-label="${escapeHtml(who)} 교사 앱에 다시 반영" ${state.membershipSyncBusy ? 'disabled' : ''}>${state.membershipSyncBusy ? '반영 중...' : '다시 반영'}</button>`
      : m.state === 'active'
        ? `<button type="button" class="btn btn-secondary btn-sm btn-resync-member" data-teacher-id="${escapeHtml(m.teacher_id)}" aria-label="${escapeHtml(who)} 교사 앱에 다시 반영" ${state.membershipSyncBusy ? 'disabled' : ''}>다시 반영</button>`
        : '';
    return `
      <tr${notSynced ? ' class="row-attention"' : ''}>
        <td><strong class="nowrap">${escapeHtml(m.display_name || '-')}</strong><br /><small class="mono id-text">${escapeHtml(m.teacher_id)}</small></td>
        <td data-label="이메일">${escapeHtml(m.masked_email || '-')}</td>
        <td data-label="상태" class="nowrap">${memberStateBadge(m.state)}${notSynced ? '<br /><span class="badge badge-rejected">앱 반영 안 됨</span>' : ''}</td>
        <td data-label="소속일" class="nowrap"><small>${escapeHtml(shortDate(m.joined_at))}</small></td>
        <td><div class="actions">${syncButton}</div></td>
      </tr>
    `;
  }).join('');

  // A teacher-app failure names the teacher and carries its retry button; the row below is marked too.
  const modalAlertHtml = state.membershipModalError
    ? `<div class="alert alert-danger" role="alert">
        ${syncTeacher ? `<strong>${escapeHtml(memberName(syncTeacher))}</strong> · ` : ''}${escapeHtml(state.membershipModalError)}
        ${syncTeacher ? `<div class="row-end"><button type="button" class="btn btn-primary btn-sm" id="btn-resync-teacher-app" ${state.membershipSyncBusy ? 'disabled' : ''}>${state.membershipSyncBusy ? '반영 중...' : '교사 앱에 다시 반영'}</button></div>` : ''}
      </div>`
    : state.membershipModalSuccess
    ? `<div class="alert alert-info" role="status">${escapeHtml(state.membershipModalSuccess)}</div>`
    : '';

  return `
    <div class="modal-backdrop">
      <div class="modal-dialog wide" role="dialog" aria-modal="true" aria-labelledby="modal-title">
        <div class="modal-header">
          <div>
            <h3 id="modal-title">${escapeHtml(school.name)} 소속 교사</h3>
            <small class="muted-small mono">학교 ID: ${escapeHtml(school.school_id)}</small>
          </div>
          <button class="modal-close" id="modal-close-btn">&times;</button>
        </div>
        <div class="modal-body">
          ${modalAlertHtml}

          <!-- Section 1: Member Directory -->
          <div>
            <div class="row-between">
              <h4>소속 교사 명부</h4>
              <div class="row-gap">
                <select id="member-state-filter" class="select-input compact" aria-label="소속 상태">
                  <option value="" ${state.schoolMembersFilterState === '' ? 'selected' : ''}>전체 상태</option>
                  <option value="active" ${state.schoolMembersFilterState === 'active' ? 'selected' : ''}>정상 소속</option>
                  <option value="suspended" ${state.schoolMembersFilterState === 'suspended' ? 'selected' : ''}>소속 중지</option>
                  <option value="legacy_unassigned" ${state.schoolMembersFilterState === 'legacy_unassigned' ? 'selected' : ''}>미배정</option>
                </select>
                <button class="btn btn-secondary btn-sm" id="btn-refresh-members">새로고침</button>
              </div>
            </div>

            <div class="table-container scroll-table">
              <table class="data-table">
                <thead>
                  <tr>
                    <th>교사 / 식별자</th>
                    <th>이메일</th>
                    <th>상태</th>
                    <th>소속일</th>
                    <th aria-label="작업"></th>
                  </tr>
                </thead>
                <tbody>
                  ${members.length > 0 ? memberRows : emptyCell(5, state.schoolMembersFilterState
                    ? { title: '이 상태의 소속 교사가 없습니다.', action: { label: '전체 상태 보기', value: 'members-all' } }
                    : { title: '아직 소속 교사가 없습니다.', hint: '교사는 초대 코드로 가입하거나, 아래 "기존 교사 계정 연결"로 이 학교에 연결됩니다.' })}
                </tbody>
              </table>
            </div>
            <div class="row-between tight">
              <small class="muted-small">총 ${state.schoolMembersTotal}명 조회됨</small>
              ${state.schoolMembersHasMore ? `<button class="btn btn-secondary btn-sm" id="btn-load-more-members">다음 페이지 조회 &gt;</button>` : ''}
            </div>
          </div>

          <hr class="modal-divider" />

          <!-- Section 2: Link Existing Teacher (Stage 4) -->
          <div class="detail-box framed">
            <h4>기존 교사 계정 연결</h4>
            <p>
              이미 교사 앱을 쓰던 교사를 다시 가입시키지 않고 이 학교에 연결합니다. 교사 식별자를 넣고 미리보기로 확인한 뒤 확정하세요.
              기존 학급·학생·답안 자료는 그대로 남고, 연결 뒤 새로 만드는 학급에는 이 학교가 붙습니다.
            </p>

            <div class="row-gap spaced">
              <input
                type="text"
                id="link-teacher-id-input"
                class="search-input grow"
                aria-label="연결할 교사 식별자"
                placeholder="교사 식별자 (예: teacher_legacy_001)"
                value="${escapeHtml(state.membershipLinkTeacherIdInput)}"
              />
              <button class="btn btn-primary btn-sm" id="btn-preview-membership-link" ${state.isMembershipPreviewLoading ? 'disabled' : ''}>
                ${state.isMembershipPreviewLoading ? '조회 중...' : '소속 연결 미리보기'}
              </button>
            </div>

            ${preview ? `
              <div class="preview-box">
                <div class="preview-head">
                  <strong>연결 전 확인</strong>
                  <small>${escapeHtml(previewUntil)}까지 확정할 수 있습니다 (15분)</small>
                </div>
                <div class="preview-grid">
                  <div>교사: <strong>${escapeHtml(preview.teacher_name)}</strong> <small class="mono">${escapeHtml(preview.teacher_id)}</small></div>
                  <div>이메일: ${escapeHtml(preview.masked_email)}</div>
                  <div>지금 상태: ${memberStateBadge(preview.current_state)}</div>
                  <div>연결 뒤 상태: ${memberStateBadge('active')}</div>
                  <div>연결할 학교: <strong>${escapeHtml(preview.school_name)}</strong></div>
                </div>
                <div class="info-note">
                  확정하면 이 교사가 바로 이 학교 소속이 되고 감사 이력에 남습니다. 교사 계정의 비밀번호와 기존 학급 자료는 바뀌지 않습니다.
                </div>
                <div class="row-end">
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
  attachEmptyActions();

  document.querySelectorAll('.btn-retry-list').forEach((btn) => {
    btn.addEventListener('click', async () => {
      state.errorMessage = null;
      state.loadError = null;
      state.loadingTab = state.activeTab;
      render();
      await refreshData();
      state.loadingTab = null;
      render();
    });
  });

  document.querySelectorAll('.btn-clear-notice').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.infoMessage = null;
      state.errorMessage = null;
      state.loadError = null;
      render();
    });
  });

  // Tabs
  document.querySelectorAll('.tab-btn').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      const target = (e.currentTarget as HTMLElement).dataset.tab as any;
      if (target) await showTab(target);
    });
  });

  // Home boards: each board is one button that opens its room.
  document.querySelectorAll<HTMLElement>('[data-go-tab]').forEach((board) => {
    board.addEventListener('click', async () => {
      const target = board.dataset.goTab as AppState['activeTab'] | undefined;
      if (target) await showTab(target);
    });
  });

  // Schools tab events
  // Schools: the status box applies at once; the name search on "검색" or Enter.
  const searchSchools = async (focusId: string) => {
    const sInput = document.getElementById('school-search-input') as HTMLInputElement;
    const sSelect = document.getElementById('school-status-select') as HTMLSelectElement;
    state.schoolSearch = sInput.value.trim();
    state.schoolStatusFilter = sSelect.value;
    await refreshData();
    render();
    document.getElementById(focusId)?.focus();
  };
  document.getElementById('btn-school-search')?.addEventListener('click', () => { void searchSchools('btn-school-search'); });
  document.getElementById('school-search-input')?.addEventListener('keydown', (event) => {
    if ((event as KeyboardEvent).key === 'Enter' && !(event as KeyboardEvent).isComposing) {
      event.preventDefault();
      void searchSchools('school-search-input');
    }
  });
  document.getElementById('school-status-select')?.addEventListener('change', () => { void searchSchools('school-status-select'); });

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
        state.membershipSyncTeacherId = null;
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
      const data = {school, admins: [] as SchoolAdmin[], hasMore: false, loading: true, busy: false, error: '', setupUrl: '', listFailed: false};
      state.activeModal = 'school_admins'; state.modalData = data; render();
      await loadSchoolAdmins(data);
    });
  });

  document.getElementById('btn-retry-school-admins')?.addEventListener('click', () => {
    const data = state.modalData;
    data.loading = true; data.error = ''; render();
    void loadSchoolAdmins(data);
  });

  // Copy a link shown in a read-only box.
  document.querySelectorAll<HTMLButtonElement>('.btn-copy-text').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const box = document.getElementById(btn.dataset.copyFrom || '') as HTMLTextAreaElement | null;
      if (!box) return;
      const label = btn.textContent;
      try {
        await navigator.clipboard.writeText(box.value);
        btn.textContent = '복사했습니다';
      } catch {
        box.select();
        btn.textContent = '직접 복사해 주세요 (선택됨)';
      }
      setTimeout(() => { if (btn.isConnected) btn.textContent = label; }, 2000);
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
        void appAlert({
          title: '코드를 복사하지 못했습니다',
          text: '화면의 코드를 직접 골라 복사해 주세요.',
        });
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
      const schoolName = state.schools.find((x) => x.school_id === state.selectedSchoolId)?.name || '이';
      if (id && await appConfirm({
        eyebrow: '되돌릴 수 없음',
        danger: true,
        title: `${schoolName} 초대 코드를 폐기할까요?`,
        text: '이 코드로는 더 이상 가입 신청을 받을 수 없습니다. 이미 가입한 교사에게는 영향이 없습니다.',
        okLabel: '폐기하기',
      })) {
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
  onFilterChange('req-school-select', (value) => { state.requestSchoolFilter = value; });
  onFilterChange('req-status-select', (value) => { state.requestStatusFilter = value; });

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
  onFilterChange('audit-action-select', (value) => { state.auditActionFilter = value; });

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
    state.membershipSyncTeacherId = null;
    state.membershipSyncAttempts = 0;
    render();
  };
  // Closed by the operator (close, cancel, Esc): a message shown in the dialog goes with it,
  // so it does not turn up later in another dialog or room.
  const dismissModal = () => {
    state.errorMessage = null;
    closeModal();
  };
  if (closeBtn) closeBtn.addEventListener('click', dismissModal);
  if (cancelBtn) cancelBtn.addEventListener('click', dismissModal);
  if (closeBtmBtn) closeBtmBtn.addEventListener('click', dismissModal);

  closeActiveModal = dismissModal;
  if (!modalKeyListenerAttached) {
    document.addEventListener('keydown', (event) => {
      // A confirmation or "more" menu on top handles its own Esc.
      if (confirmIsOpen() || event.defaultPrevented) return;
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
        'input:not([disabled]):not([readonly]), select:not([disabled]), textarea:not([disabled]):not([readonly])');
      // Keep the dialog scrolled to the top (details first) even when the first field is further down.
      (firstField || dialog.querySelector<HTMLElement>('.modal-close'))?.focus({ preventScroll: true });
    }
  }

  const schoolAdminForm = document.getElementById('form-assign-school-admin');
  if (schoolAdminForm) schoolAdminForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const data = state.modalData;
    if (!data || data.busy) return;
    const name = (document.getElementById('school-admin-name') as HTMLInputElement).value.trim();
    const email = (document.getElementById('school-admin-email') as HTMLInputElement).value.trim();
    if (!await appConfirm({
      title: `${data.school.name}의 학교 관리자로 지정할까요?`,
      text: `${name} (${email})에게 설정 메일이 갑니다.`,
      okLabel: '지정하기',
    })) return;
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
      if (!data || !adminId || data.busy) return;
      if (!await appConfirm({
        danger: true,
        title: '이 학교 관리자의 권한을 해제할까요?',
        text: '해제한 이메일은 다시 지정할 수 없습니다.',
        okLabel: '해제하기',
      })) return;
      if (data.busy) return;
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
        state.membershipModalError = '연결할 교사 식별자를 입력해 주세요.';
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
        // The dialog is redrawn at its top: bring the preview and its confirm button into view.
        if (state.previewMembershipLinkData) {
          document.querySelector('.modal-dialog .preview-box')?.scrollIntoView({ block: 'nearest' });
        }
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
        const committed = await commitMembershipLink({
          request_id: reqId,
          teacher_id: prev.teacher_id,
          school_id: prev.school_id,
          preview_token: prev.preview_token,
          expected_revision: prev.expected_revision,
        });
        if (committed.teacher_app_synced === false) {
          state.membershipModalError = committed.teacher_app_error
            || '학교 명부에는 연결했지만 교사 앱에 반영하지 못했습니다.';
          state.membershipSyncTeacherId = prev.teacher_id;
          state.membershipSyncAttempts = 0;
        } else {
          state.membershipModalSuccess = '소속을 연결했습니다. 교사가 다시 로그인하면 학교가 보입니다.';
          state.membershipSyncTeacherId = null;
        }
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

  const runResync = async (teacherId: string) => {
    const school = state.selectedMemberSchool;
    if (!school || state.membershipSyncBusy) return;
    const reqId = 'req_' + Math.random().toString(36).substring(2, 10) + Date.now().toString(36);
    state.membershipSyncBusy = true;
    state.membershipModalError = null;
    state.membershipModalSuccess = null;
    render();
    try {
      await syncMembershipLink({ request_id: reqId, teacher_id: teacherId, school_id: school.school_id });
      state.membershipModalSuccess = `${state.schoolMembers.find((m) => m.teacher_id === teacherId)?.display_name || teacherId} · 교사 앱에 반영했습니다. 교사가 다시 로그인하면 학교가 보입니다.`;
      state.membershipSyncTeacherId = null;
      state.membershipSyncAttempts = 0;
    } catch (err: any) {
      state.membershipSyncAttempts = state.membershipSyncTeacherId === teacherId ? state.membershipSyncAttempts + 1 : 1;
      state.membershipSyncTeacherId = teacherId;
      const when = shortTime(new Date().toISOString());
      const detail = err.message && !err.message.includes('반영하지 못') ? `${err.message} ` : '';
      state.membershipModalError = `교사 앱에 다시 반영하지 못했습니다(${state.membershipSyncAttempts}번째 시도, ${when}). ${detail}잠시 뒤 다시 시도하고, 계속 안 되면 개발 담당자에게 알려 주세요.`;
    } finally {
      state.membershipSyncBusy = false;
      render();
    }
  };
  document.getElementById('btn-resync-teacher-app')?.addEventListener('click', () => {
    if (state.membershipSyncTeacherId) void runResync(state.membershipSyncTeacherId);
  });
  document.querySelectorAll('.btn-resync-member').forEach((btn) => {
    btn.addEventListener('click', () => {
      const teacherId = btn.getAttribute('data-teacher-id');
      if (teacherId) void runResync(teacherId);
    });
  });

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
      if (status === 'archived' && s.status !== 'archived' && !await appConfirm({
        eyebrow: '보관',
        danger: true,
        title: `${name || s.name}을(를) 보관할까요?`,
        text: '보관한 학교는 새 교사 가입과 초대 코드 발급이 막힙니다. 학교 자료와 연결 기록은 그대로 남고, 나중에 상태를 바꿔 되살릴 수 있습니다.',
        okLabel: '보관하기',
      })) return;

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
          title: `제${res.invite.generation}세대 초대 코드를 만들었습니다`,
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
          title: `제${res.invite.generation}세대 새 코드로 바꿨습니다`,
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
  onFilterChange('school-app-status', (value) => {
    state.schoolApplicationStatus = value;
    state.schoolApplicationSetup = null;
  });
  document.querySelectorAll('.btn-school-app-approve').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      const id = (e.currentTarget as HTMLElement).dataset.id;
      const app = state.schoolApplications.find((row) => row.application_id === id);
      if (!app) return;
      const button = e.currentTarget as HTMLButtonElement;
      if (!await appConfirm({
        eyebrow: '승인',
        title: `${app.school_name} 신청을 승인할까요?`,
        text: `학교가 새로 등록되고, 신청자 ${app.applicant_name} (${app.applicant_email})이(가) 이 학교의 관리자로 지정되어 비밀번호 설정 메일을 받습니다.`,
        okLabel: '승인하기',
      })) return;
      button.disabled = true;
      try {
        const result = await approveSchoolApplication(app.application_id, app.revision);
        const url = result.school_admin?.setup_url || '';
        const emailed = result.school_admin?.setup_email_status === 'sent';
        state.schoolApplicationSetup = url ? { school: app.school_name, url, emailed } : null;
        // With a link, the green box under the filter says it all; one message, not two.
        state.infoMessage = url
          ? null
          : `'${app.school_name}' 학교를 승인했습니다. 설정 링크를 만들지 못했으니 학교 탭 ⋯ → "학교 관리자"에서 같은 이메일로 다시 지정해 주세요.`;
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
      const asked = await appConfirmWithInput({
        eyebrow: '반려',
        danger: true,
        title: `${app.school_name} 신청을 반려할까요?`,
        okLabel: '반려하기',
        input: { label: '반려 사유(선택)', maxLength: 500 },
      });
      if (!asked.ok) return;
      const reason = asked.value;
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
  onFilterChange('game-review-status', (value) => { state.gameReviewStatus = value; });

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
      showFieldError(reasonInputId, '사유를 입력해 주세요.');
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
  document.getElementById('btn-game-approve')?.addEventListener('click', async () => {
    const game: GameSubmission = state.modalData;
    if (!game || !await appConfirm({
      eyebrow: '승인',
      title: `'${game.title}' 게임을 승인할까요?`,
      text: game.visibility === 'public'
        ? '"마켓 공개"로 제출된 게임이라 승인하면 바로 마켓플레이스에 게시됩니다.'
        : '"비공개"로 제출된 게임이라 승인해도 마켓플레이스에는 게시되지 않습니다.',
      okLabel: '승인하기',
    })) return;
    await decideGame('approve');
  });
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
