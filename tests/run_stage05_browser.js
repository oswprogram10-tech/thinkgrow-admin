/* Stage 5 acceptance flow. All browser traffic is restricted to loopback apps. */
'use strict';

const { chromium } = require('playwright');

const required = (name) => {
  const value = process.env[name];
  if (!value) throw new Error('missing test configuration');
  return value;
};
const assert = (condition) => {
  if (!condition) throw new Error('acceptance assertion failed');
};

const adminUrl = required('STAGE05_ADMIN_URL');
const teacherUrl = required('STAGE05_TEACHER_URL');
const adminEmail = required('STAGE05_ADMIN_EMAIL');
const adminPassword = required('STAGE05_ADMIN_PASSWORD');
const teacherEmail = required('STAGE05_TEACHER_EMAIL');
const teacherName = required('STAGE05_TEACHER_NAME');
const schoolName = required('STAGE05_SCHOOL_NAME');
const result = { ok: false, stage: 'startup', school_id: null, request_id: null, class_id: null };
let stage = result.stage;
let browser;
let registrationHttpStatus = null;
let registrationErrorCode = null;
let registrationRequestFailure = null;
let loginHttpStatus = null;
let loginErrorCode = null;
let loginRequestFailure = null;
let setupSaveSummary = null;

async function localOnly(context) {
  await context.route('**/*', (route) => {
    let hostname = '';
    try { hostname = new URL(route.request().url()).hostname; } catch (_) { /* abort malformed URL */ }
    if (hostname === '127.0.0.1' || hostname === 'localhost' || hostname === '[::1]') {
      return route.continue();
    }
    return route.abort();
  });
}

async function main() {
  const chromePath = required('STAGE05_CHROME_PATH');
  browser = await chromium.launch({
    headless: true,
    executablePath: chromePath,
    args: ['--no-first-run', '--no-default-browser-check'],
  });
  const adminContext = await browser.newContext();
  const teacherContext = await browser.newContext();
  await localOnly(adminContext);
  await localOnly(teacherContext);
  const adminPage = await adminContext.newPage();
  const teacherPage = await teacherContext.newPage();
  adminPage.setDefaultTimeout(20000);
  teacherPage.setDefaultTimeout(20000);
  const pageErrors = [];
  adminPage.on('pageerror', (error) => pageErrors.push(error.name || 'Error'));
  teacherPage.on('pageerror', (error) => pageErrors.push(error.name || 'Error'));

  try {
    stage = 'administrator-login';
    await adminPage.goto(adminUrl, { waitUntil: 'domcontentloaded' });
    await adminPage.locator('#email').fill(adminEmail);
    await adminPage.locator('#password').fill(adminPassword);
    await adminPage.locator('#submit-btn').click();
    await adminPage.getByRole('heading', { name: '생각쑥쑥 관리자 콘솔' }).waitFor();

    stage = 'school-open-tab';
    await adminPage.getByRole('tab', { name: '학교 관리', exact: true }).click();
    stage = 'school-open-create-modal';
    await adminPage.locator('#btn-open-create-school').click();
    stage = 'school-fill-form';
    await adminPage.locator('#create-school-name').fill(schoolName);
    await adminPage.locator('#create-school-region').fill('합성 시험 지역');
    stage = 'school-submit-form';
    await adminPage.locator('#form-create-school button[type="submit"]').click();
    stage = 'school-await-row';
    const schoolRow = adminPage.locator('tr').filter({ hasText: schoolName });
    await schoolRow.waitFor();
    result.school_id = (await schoolRow.locator('td small').first().innerText()).trim();
    assert(result.school_id.length >= 16);

    stage = 'invite-open-tab';
    await adminPage.getByRole('tab', { name: '초대 코드 관리', exact: true }).click();
    stage = 'invite-select-school';
    await adminPage.locator('#invite-school-select').selectOption(result.school_id);
    stage = 'invite-open-form';
    await adminPage.locator('#btn-open-issue-invite').click();
    stage = 'invite-fill-form';
    await adminPage.locator('#invite-max-uses').fill('1');
    await adminPage.locator('#invite-expires-days').fill('2');
    stage = 'invite-submit-form';
    await adminPage.locator('#form-issue-invite button[type="submit"]').click();
    stage = 'invite-read-one-time-code';
    const inviteCode = (await adminPage.locator('#secret-code-text').innerText()).trim();
    assert(inviteCode.length > 20);

    stage = 'teacher-application';
    await teacherPage.goto(teacherUrl, { waitUntil: 'domcontentloaded' });
    await teacherPage.locator('summary').filter({ hasText: '학교 코드로 가입 신청' }).click();
    await teacherPage.locator('#school-code-preview-form input[name="invite_code"]').fill(inviteCode);
    await teacherPage.locator('#school-code-preview-form button[type="submit"]').click();
    await teacherPage.locator('#school-application-form').waitFor({ state: 'visible' });
    assert((await teacherPage.locator('#school-application-school').innerText()).includes(schoolName));
    await teacherPage.locator('#school-application-form input[name="name"]').fill(teacherName);
    await teacherPage.locator('#school-application-form input[name="email"]').fill(teacherEmail);
    await teacherPage.locator('#school-application-form button[type="submit"]').click();
    await teacherPage.locator('#school-application-receipt').waitFor({ state: 'visible' });
    result.request_id = (await teacherPage.locator('#school-application-request-id').innerText()).trim();
    const applicantKey = (await teacherPage.locator('#school-application-key').innerText()).trim();
    assert(result.request_id.length >= 16 && applicantKey.length >= 32);
    assert(await teacherPage.locator('#school-registration-completion-form').isHidden());

    stage = 'administrator-approval';
    await adminPage.getByRole('tab', { name: '가입 요청함', exact: true }).click();
    const requestRow = adminPage.locator('tr').filter({ hasText: teacherEmail });
    await requestRow.waitFor();
    await requestRow.locator('.btn-review-request').click();
    await adminPage.locator('#btn-do-approve').click();
    await adminPage.locator('.modal-backdrop').waitFor({ state: 'detached' });
    await adminPage.locator('tr').filter({ hasText: teacherEmail }).getByText('승인됨').waitFor();

    stage = 'approved-teacher-load-status-form';
    await teacherPage.locator('#school-application-status-form input[name="request_id"]').fill(result.request_id);
    await teacherPage.locator('#school-application-status-form input[name="applicant_key"]').fill(applicantKey);
    stage = 'approved-teacher-check-status';
    await teacherPage.locator('#school-application-status-form button[type="submit"]').click();
    stage = 'approved-teacher-await-completion-form';
    await teacherPage.locator('#school-registration-completion-form').waitFor({ state: 'visible' });

    // The server must enforce the email bound to approval, without consuming it.
    stage = 'approved-teacher-email-mismatch-guard';
    await teacherPage.locator('#school-registration-completion-form input[name="email"]').fill(`wrong-${teacherEmail}`);
    await teacherPage.locator('#school-registration-completion-form input[name="password"]').fill('Synthetic-Teacher-Pass-1!');
    const mismatchResponsePromise = teacherPage.waitForResponse(
      (response) => response.url().endsWith('/api/essay/register'), { timeout: 12000 });
    await teacherPage.locator('#school-registration-completion-form button[type="submit"]').click();
    const mismatchResponse = await mismatchResponsePromise;
    const mismatchBody = await mismatchResponse.json().catch(() => ({}));
    let expectedMessageVisible = true;
    try {
      await teacherPage.locator('#school-application-status').getByText('이메일 주소와 일치하지 않습니다')
        .waitFor({ timeout: 3000 });
    } catch (_) { expectedMessageVisible = false; }
    const mismatchMessage = await teacherPage.locator('#school-application-status').innerText().catch(() => '');
    result.mismatch_guard = { http_status: mismatchResponse.status(), code: mismatchBody.code || null,
      expected_message_visible: expectedMessageVisible,
      message: mismatchMessage.slice(0, 140) };
    assert(mismatchResponse.status() === 409 && result.mismatch_guard.expected_message_visible);
    assert(await teacherPage.locator('#school-registration-completion-form').isVisible());

    let registeredTeacherId = null;
    teacherPage.on('response', async (response) => {
      if (response.url().endsWith('/api/essay/register')) {
        registrationHttpStatus = response.status();
        try {
          const body = await response.json();
          if (response.status() === 201) registeredTeacherId = body.id || null;
          registrationErrorCode = typeof body.code === 'string' ? body.code : null;
        } catch (_) { /* keep only the HTTP status */ }
      } else if (response.url().endsWith('/api/essay/login')) {
        loginHttpStatus = response.status();
        try {
          const body = await response.json();
          loginErrorCode = typeof body.code === 'string' ? body.code : null;
        } catch (_) { /* keep only the HTTP status */ }
      }
    });
    teacherPage.on('requestfailed', (request) => {
      if (request.url().endsWith('/api/essay/register')) {
        registrationRequestFailure = request.failure()?.errorText?.split(' ')[0] || 'request-failed';
      } else if (request.url().endsWith('/api/essay/login')) {
        loginRequestFailure = request.failure()?.errorText?.split(' ')[0] || 'request-failed';
      }
    });
    stage = 'approved-teacher-create-account';
    await teacherPage.evaluate(() => {
      window.__stage05RegistrationEventObserved = false;
      window.addEventListener('thinkgrow:teacher-registration-complete', () => {
        window.__stage05RegistrationEventObserved = true;
      }, { once: true });
    });
    await teacherPage.locator('#school-registration-completion-form input[name="email"]').fill(teacherEmail);
    await teacherPage.locator('#school-registration-completion-form button[type="submit"]').click();
    stage = 'approved-teacher-await-auto-login';
    try {
      await teacherPage.locator('#auth').waitFor({ state: 'hidden' });
      await teacherPage.locator('#workspace').waitFor({ state: 'visible' });
    } catch (error) {
      result.diagnostic = {
        registration_http_status: registrationHttpStatus,
        registration_error_code: registrationErrorCode,
        registration_request_failure: registrationRequestFailure,
        login_http_status: loginHttpStatus,
        login_error_code: loginErrorCode,
        login_request_failure: loginRequestFailure,
        account_notice: (await teacherPage.locator('#notice').innerText().catch(() => '')).slice(0, 180),
        account_created_panel_visible: await teacherPage.locator('#created-account').isVisible().catch(() => false),
        registration_event_observed: await teacherPage.evaluate(() => window.__stage05RegistrationEventObserved === true).catch(() => false),
        auth_panel_hidden: await teacherPage.locator('#auth').evaluate((node) => node.hidden).catch(() => false),
        workspace_visible: await teacherPage.locator('#workspace').isVisible().catch(() => false),
        page_error_types: pageErrors.slice(0, 5),
      };
      throw error;
    }
    stage = 'approved-teacher-await-first-run';
    await teacherPage.getByRole('heading', { name: /처음 사용하기/ }).waitFor();

    stage = 'first-run-settings';
    await teacherPage.locator('[name="setupSchool"]').fill(schoolName);
    await teacherPage.getByRole('button', { name: '다음 단계' }).click();
    await teacherPage.getByRole('button', { name: '다음 단계' }).click();
    for (const field of ['purpose', 'items', 'retention', 'contact', 'deletion_procedure',
      'backup_retention', 'consent_procedure', 'confirmation_note']) {
      await teacherPage.locator(`[name="${field}"]`).fill(`합성 브라우저 시험 전용 설정 (${field}); 실제 학교 정책·승인 아님`);
    }
    await teacherPage.locator('[name="setupPolicyApproved"]').check();
    for (const field of ['school_processing', 'overseas_storage', 'public_endpoint']) {
      await teacherPage.locator(`[name="${field}"]`).selectOption('approved');
    }
    await teacherPage.locator('[name="schoolApprover"]').fill('합성 시험 역할 (실제 승인 아님)');
    await teacherPage.locator('[name="schoolReference"]').fill('에뮬레이터 전용 합성 E2E 기록; 실제 학교 승인·운영 설정 아님');
    await teacherPage.getByRole('button', { name: '다음 단계' }).click();
    await teacherPage.locator('[name="setupAcknowledged"]').check();
    teacherPage.on('request', (request) => {
      if (!request.url().endsWith('/api/essay/teacher-setup-save')) return;
      try {
        const payload = JSON.parse(request.postData() || '{}');
        const approvals = payload.cloud_approvals || {};
        setupSaveSummary = {
          complete: payload.complete === true,
          has_school: Boolean(payload.document?.school),
          acknowledged: payload.document?.acknowledged === true,
          policy_approved: payload.policy?.approved === true,
          approval_states: ['school_processing', 'overseas_storage', 'public_endpoint']
            .map((key) => approvals[key] || 'missing'),
          has_approver: Boolean(approvals.approver),
          has_reference: Boolean(approvals.reference),
        };
      } catch (_) { setupSaveSummary = { parse_failed: true }; }
    });
    const setupSaveResponse = teacherPage.waitForResponse(
      (response) => response.url().endsWith('/api/essay/teacher-setup-save'), { timeout: 30000 });
    await teacherPage.getByRole('button', { name: '설정 저장 후 시작' }).click();
    const savedSetupResponse = await setupSaveResponse;
    assert(savedSetupResponse.status() === 200);
    stage = 'first-run-await-ready-notice';
    await teacherPage.getByText('운영 설정을 저장했습니다. 학급 기능을 이용할 수 있습니다.', { exact: true }).waitFor();
    await teacherPage.getByRole('button', { name: '학급·학생 관리' }).waitFor();

    stage = 'first-run-verify-cloud-readiness';
    const readiness = await teacherPage.evaluate(async () => {
      const response = await fetch('/api/essay/teacher-setup', { cache: 'no-store' });
      const setup = response.ok ? await response.json() : {};
      return {
        response_status: response.status,
        completed: setup.completed === true,
        has_school: Boolean(setup.document?.school),
        acknowledged: setup.document?.acknowledged === true,
        policy_approved: setup.policy?.approved === true,
        approval_states: ['school_processing', 'overseas_storage', 'public_endpoint']
          .map((key) => setup.cloud_approvals?.[key] || 'missing'),
        has_approver: Boolean(setup.cloud_approvals?.approver),
        has_reference: Boolean(setup.cloud_approvals?.reference),
        data_access_allowed: setup.cloud?.data_access_allowed === true,
      };
    });
    if (!readiness.data_access_allowed) result.diagnostic = { readiness, setup_save: setupSaveSummary };
    assert(readiness.data_access_allowed);

    stage = 'school-linked-class-open';
    await teacherPage.getByRole('button', { name: '학급·학생 관리' }).click();
    const classForm = teacherPage.locator('#workspace section.card').filter({
      has: teacherPage.getByRole('heading', { name: '학급 만들기' }),
    });
    stage = 'school-linked-class-fill';
    await classForm.locator('input[name="name"]').fill('합성 4학년 1반');
    await classForm.locator('input[name="grade"]').fill('4');
    await classForm.locator('input[name="section"]').fill('1');
    stage = 'school-linked-class-save';
    const classSaveResponse = teacherPage.waitForResponse(
      (response) => response.url().endsWith('/api/essay/class') && response.request().method() === 'POST',
      { timeout: 30000 });
    await classForm.getByRole('button', { name: '학급 저장' }).click();
    const savedClassResponse = await classSaveResponse;
    assert(savedClassResponse.ok());
    stage = 'school-linked-class-confirm';
    const classData = await teacherPage.evaluate(async () => {
      const response = await fetch('/api/essay/classes', { cache: 'no-store' });
      return { status: response.status, rows: response.ok ? await response.json() : [] };
    });
    assert(classData.status === 200 && Array.isArray(classData.rows));
    const createdClass = classData.rows.find((row) => row.school_id === result.school_id && row.name === '합성 4학년 1반');
    assert(createdClass && createdClass.id);
    result.class_id = createdClass.id;
    if (registeredTeacherId) result.teacher_id = registeredTeacherId;

    stage = 'page-errors';
    assert(pageErrors.length === 0);
    result.ok = true;
    result.stage = 'complete';
    await teacherContext.close();
    await adminContext.close();
    return result;
  } finally {
    if (browser) await browser.close();
  }
}

main().then((summary) => {
  process.stdout.write(`STAGE05_RESULT=${JSON.stringify(summary)}\n`);
}).catch((error) => {
  if (stage === 'approved-teacher-await-auto-login') {
    result.diagnostic ||= {
      registration_http_status: registrationHttpStatus,
      registration_error_code: registrationErrorCode,
      registration_request_failure: registrationRequestFailure,
      login_http_status: loginHttpStatus,
      login_error_code: loginErrorCode,
      login_request_failure: loginRequestFailure,
    };
  }
  process.stdout.write(`STAGE05_RESULT=${JSON.stringify({
    ...result, ok: false, stage, error_type: error && error.name ? error.name : 'Error',
  })}\n`);
  process.exitCode = 1;
});
