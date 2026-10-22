# ThinkGrow Firestore Composite Indexes Specification

This document specifies the authoritative Cloud Firestore composite indexes required by `thinkgrow-admin` (Stage 2) to execute bounded, indexed queries without full-collection table scans.

## Public signup rate-limit TTL

The existing teacher platform writes only hashed actor/subject identifiers to `publicSignupRateLimits`. Its Firebase index configuration sets Firestore TTL on the native timestamp field `delete_after`. These records are not Admin UI data and must not be exposed to browsers. Deploy the corresponding TTL configuration only during the approved platform release stage.

---

## 1. Required Composite Indexes

### 1.1 Collection: `schools`
| Fields | Order | Purpose |
|---|---|---|
| `status` (ASC), `created_at` (DESC) | `status` ASC, `created_at` DESC | Filtering schools by operational status with newest-first ordering |
| `status` (ASC), `name_key` (ASC) | `status` ASC, `name_key` ASC | Combined status filter with prefix range search on normalized name |

### 1.2 Collection: `schoolInvites`
| Fields | Order | Purpose |
|---|---|---|
| `school_id` (ASC), `generation` (DESC) | `school_id` ASC, `generation` DESC | Listing school invite codes in descending generation order |

### 1.3 Collection: `teacherJoinRequests`
| Fields | Order | Purpose |
|---|---|---|
| `school_id` (ASC), `created_at` (DESC) | `school_id` ASC, `created_at` DESC | Listing join requests for a specific school ordered newest-first |
| `status` (ASC), `created_at` (DESC) | `status` ASC, `created_at` DESC | Queue filtering by status (`pending`, `approved`, etc.) ordered newest-first |
| `school_id` (ASC), `status` (ASC), `created_at` (DESC) | `school_id` ASC, `status` ASC, `created_at` DESC | Combined school + status filter for operator queue management |

### 1.4 Collection: `adminAuditLogs`
| Fields | Order | Purpose |
|---|---|---|
| `action` (ASC), `timestamp` (DESC) | `action` ASC, `timestamp` DESC | Audit log query filtered by administrative action ordered newest-first |
| `target_type` (ASC), `timestamp` (DESC) | `target_type` ASC, `timestamp` DESC | Audit log query filtered by entity type |
| `admin_uid` (ASC), `timestamp` (DESC) | `admin_uid` ASC, `timestamp` DESC | Audit log query filtered by operator UID |

### 1.5 Collection: `schoolMemberships`
| Fields | Order | Purpose |
|---|---|---|
| `school_id` (ASC), `joined_at` (DESC) | `school_id` ASC, `joined_at` DESC | Listing school member directory ordered newest-first |
| `school_id` (ASC), `state` (ASC), `joined_at` (DESC) | `school_id` ASC, `state` ASC, `joined_at` DESC | Filtering school members by membership state (`active`, `suspended`, `legacy_unassigned`) |

---

## 2. Query Bounds & Cursor Specification
- **Page Fetch Bound:** The page query returns at most `.limit(page_size + 1)` documents (where `page_size <= 100`). Exact `total_count` uses Firestore's native aggregation query; the application never falls back to downloading all matching documents.
- **Stable Ordering:** Every paginated query orders by its primary sort field and then by document ID (`__name__`) in the same direction so equal sort values cannot cause skipped or duplicated documents. Newest-first and generation listings use DESC/DESC; normalized school-name searches use ASC/ASC. This matches the implicit document-ID direction of the indexes above and avoids extra mixed-direction indexes.
- **Cursor Structure:** Opaque URL-safe Base64 token containing:
  - `sf`: Sort field name
  - `sv`: Sort field value of the boundary document
  - `id`: Boundary document ID
  - `fh`: SHA-256 16-char digest of active query filters (detects accidental reuse with different filters; it is not a cryptographic signature and does not prevent deliberate token modification)
- **Search Rule:** School search operates via range prefix query on `name_key` (`name_key >= query` and `name_key <= query + '\uf8ff'`), strictly bound to indexed range scans rather than full-collection table scans.
