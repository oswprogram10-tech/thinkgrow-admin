export interface AdminProfile {
  uid: string;
  email: string;
  permissions: string[];
}

export interface SessionResponse {
  admin: AdminProfile;
  csrf_token: string;
}

export interface ErrorResponse {
  code: string;
  message: string;
  details?: Record<string, unknown>;
  retryable?: boolean;
}

export interface HealthResponse {
  status: string;
  app_env: string;
  firebase_project_id: string;
  cookie_secure: boolean;
}

export interface School {
  schema_version: number;
  school_id: string;
  name: string;
  name_key: string;
  region: string;
  institution_code?: string | null;
  status: 'active' | 'enrollment_closed' | 'archived';
  created_at: string;
  updated_at: string;
  revision: number;
}

export interface SchoolCreateResponse {
  school: School;
}

export interface SchoolAdmin {
  admin_id: string;
  name: string;
  email: string;
  state: 'active' | 'disabled';
}

export interface SchoolAdminList {
  school_id: string;
  admins: SchoolAdmin[];
  has_more: boolean;
}

export interface SchoolAdminAssignment {
  school_id: string;
  admin_id: string;
  state: string;
  setup_url: string | null;
  setup_link_status: string;
  setup_email_status?: 'sent' | 'failed' | 'not_requested';
}

export interface SchoolListResponse {
  schools: School[];
  total_count: number;
  page_size: number;
  next_cursor?: string | null;
  has_more?: boolean;
}

export interface Invite {
  schema_version: number;
  invite_id: string;
  school_id: string;
  status: 'active' | 'revoked';
  expires_at: string;
  max_uses: number;
  successful_uses: number;
  reserved_uses: number;
  created_by_admin_uid: string;
  generation: number;
  revision: number;
  memo?: string | null;
  created_at: string;
  updated_at: string;
}

export interface InviteIssueResponse {
  invite: Invite;
  code: string;
}

export interface InviteListResponse {
  invites: Invite[];
  total_count?: number;
  next_cursor?: string | null;
  has_more?: boolean;
}

export interface JoinRequest {
  schema_version: number;
  request_id: string;
  school_id: string;
  school_name?: string | null;
  invite_id: string;
  invite_generation: number;
  name: string;
  email: string;
  status: 'pending' | 'approved' | 'completing' | 'completed' | 'rejected' | 'withdrawn' | 'expired' | 'revoked';
  request_expires_at: string;
  approval_expires_at?: string | null;
  approval_revision?: number | null;
  decided_by_admin_uid?: string | null;
  decided_at?: string | null;
  public_reason?: string | null;
  internal_note?: string | null;
  capacity_reserved: boolean;
  completed_teacher_id?: string | null;
  revision: number;
  created_at: string;
  updated_at: string;
}

export interface JoinRequestListResponse {
  requests: JoinRequest[];
  pending_count: number;
  total_count: number;
  page_size: number;
  next_cursor?: string | null;
  has_more?: boolean;
}

export interface AuditEvent {
  schema_version: number;
  event_id: string;
  admin_uid: string;
  action: string;
  target_type: string;
  target_id: string;
  before_summary?: Record<string, unknown> | null;
  after_summary?: Record<string, unknown> | null;
  result: string;
  request_id?: string | null;
  timestamp: string;
  admin_email?: string | null;
}

export interface AuditListResponse {
  events: AuditEvent[];
  total_count: number;
  page_size: number;
  next_cursor?: string | null;
  has_more?: boolean;
}

export interface SchoolMember {
  teacher_id: string;
  school_id: string;
  state: 'active' | 'suspended' | 'legacy_unassigned';
  display_name?: string | null;
  masked_email?: string | null;
  joined_at: string;
  revision: number;
}

export interface SchoolMemberListResponse {
  members: SchoolMember[];
  total_count: number;
  page_size: number;
  next_cursor?: string | null;
  has_more?: boolean;
}

export interface MembershipLinkPreviewRequest {
  teacher_id: string;
  school_id: string;
}

export interface MembershipLinkPreviewResponse {
  teacher_id: string;
  teacher_name: string;
  masked_email: string;
  school_id: string;
  school_name: string;
  current_state: string;
  current_school_id?: string | null;
  target_state: string;
  preview_token: string;
  preview_hash: string;
  expected_revision: number;
  expires_at: string;
}

export interface MembershipLinkCommitRequest {
  request_id: string;
  teacher_id: string;
  school_id: string;
  preview_token: string;
  expected_revision: number;
}

export interface MembershipLinkCommitResponse {
  success: boolean;
  membership: SchoolMember;
  teacher_app_synced?: boolean;
  teacher_app_error?: string | null;
  teacher_app_error_code?: string | null;
}

export interface MembershipLinkSyncRequest {
  request_id: string;
  teacher_id: string;
  school_id: string;
}

export interface MembershipLinkSyncResponse {
  success: boolean;
  teacher_app_synced: boolean;
  membership: SchoolMember;
}

export interface GameLocalCompat {
  compatible: boolean;
  reasons: string[];
  rules?: string;
}

export interface GameSubmission {
  id: string;
  title: string;
  version: string;
  category: string;
  description: string;
  status: 'pending_review' | 'approved' | 'rejected' | 'revoked' | string;
  visibility: string;
  created_at: string | null;
  updated_at: string | null;
  reviewed_at: string | null;
  rejection_reason: string | null;
  revoked_at: string | null;
  revoke_reason: string | null;
  package_hash: string | null;
  package_bytes: number | null;
  unpacked_bytes: number | null;
  file_count: number | null;
  entry_file: string | null;
  signature_status: string | null;
  local_compat: GameLocalCompat | null;
  marketplace_shared: boolean;
  marketplace_share_id: string | null;
  can_review: boolean;
  package?: {
    manifest: Record<string, unknown> | null;
    files: Array<{ path?: string; bytes?: number } | string> | null;
    files_truncated: boolean;
    entry_preview: string | null;
    entry_preview_truncated: boolean;
    verification: Record<string, unknown> | null;
    terms_version: string | null;
  };
}

export interface SchoolApplication {
  application_id: string;
  school_name: string;
  region: string;
  institution_code: string | null;
  applicant_name: string;
  applicant_email: string;
  status: 'pending' | 'approved' | 'rejected';
  school_id: string | null;
  school_admin_id: string | null;
  public_reason: string | null;
  decided_at: string | null;
  revision: number;
  created_at: string;
}
