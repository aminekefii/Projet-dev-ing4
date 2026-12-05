# Exam vouchers on Django — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Final Exams and the admin Vouchers page run on Django, with the white-test gate, the fixed "Request again",
and "Mark as earned" setting the enrolment to earned.

**Architecture:** New app `backend/vouchers` (`VoucherRequest`; rules in `vouchers/services.py`; derived `state` =
'earned' when the enrolment is earned). Student and admin APIViews under `/api/vouchers/`. `courses.CancelView`
blocks cancelling while a request is pending or approved. Frontend `vouchers.ts` switches to Django; the two pages gain
white-test states, the Earned filter and "Mark as earned".

**Tech Stack:** Django 6.1, DRF 3.18, PostgreSQL 17 (SQLite locally), React 19 + TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-05-vouchers-backend-design.md`

## Global Constraints

- Voucher `status`: `pending` / `approved` / `rejected`. Derived `state`: `'earned'` if the enrolment for (user, cert)
  has `status == 'earned'`, else `status`. Filters, counts, tags and allowed actions use `state`.
- Eligible to request = enrolment `progress >= 100` AND `whitetest.services.has_passed(user, cert)`; checked only on
  request.
- Allowed actions by state: approve / reject only from `pending`; reset only from `approved` or `rejected`; earn only
  from `approved`.
- Messages verbatim: "Certification not found." (404), "Finish every video to request a voucher." (403), "Pass the
  white test before requesting a voucher." (403), "Voucher request not found." (404), "Incorrect admin password — the
  voucher was not approved." (400), "This request cannot be changed that way." (400), "You have a voucher request for
  this certification, so it can't be cancelled." (400), "You do not have access to this page." (403).
- `reject` is the wire name; the button says "Decline". Voucher code never stored; mailto built in the browser.
- `{detail}` errors; `cert_json`, `IsStudent` from `courses/views.py`; `IsAdmin` from `contact/views.py`. CSRF on POST.
- Backend comments in French.

## Review Focus

- Student with an approved voucher tries to cancel the course → 400 with the message, enrolment and request intact.
  Test in Task 2 (`test_cancel_blocked_by_pending_or_approved`).
- Re-request after rejection → pending again with a new `requested_at`, `decided_at` cleared (the v1 bug). Test in
  Task 1 (`test_request_after_reject_goes_back_to_pending`).
- Approve with wrong / empty password → 400, status still pending. Test in Task 2 (`test_approve_wrong_password`).
- Earned row: no admin action allowed (reset / approve / reject / earn → 400) and the student sees `voucher: 'earned'`.
  Test in Task 1 (`test_earned_is_final`) and Task 2 (`test_student_list_shows_earned`).
- Progress drops below 100 after a request → the row still appears on Final Exams and earn still works. Test in Task 1
  (`test_existing_request_not_rechecked`) and Task 2 (`test_student_list_keeps_rows_with_requests`).

---

### Task 1: Model, rules and admin

**Files:**
- Create: `backend/vouchers/{__init__,apps,models,services,admin,tests}.py`, `backend/vouchers/migrations/0001_initial.py` (makemigrations)
- Modify: `backend/config/settings.py` (`'vouchers'` in `INSTALLED_APPS`)

**Interfaces:**
- Produces, `vouchers/models.py`: `VoucherRequest(user, certification, status, requested_at, decided_at)` as the spec's
  Model section; `unique_together`/`UniqueConstraint` on (user, certification); constants `PENDING`, `APPROVED`, `REJECTED`, `EARNED = 'earned'`.
- Produces, `vouchers/services.py`:
  - `state(voucher) -> str` — derived state (one enrolment lookup)
  - `enrolment_for(user, certification) -> Enrolment | None`
  - `request_voucher(user, certification) -> VoucherRequest` — assumes eligibility already checked by the caller;
    create pending / rejected → pending (new `requested_at`, `decided_at=None`) / otherwise unchanged
  - `apply_action(voucher, action) -> None` — raises `ActionNotAllowed` for an unknown action or a state not allowed;
    approve → approved + `decided_at=now`; reject → rejected + `decided_at=now`; reset → pending + `decided_at=None`;
    earn → enrolment `status='earned'`, `earned_at=now` (missing enrolment → `ActionNotAllowed`). Runs in a
    transaction with the voucher row locked (`select_for_update`). Password checking is NOT here (view's job).
  - `class ActionNotAllowed(Exception)`

- [ ] **Step 1: Write tests in `vouchers/tests.py`, class `VoucherServicesTests`** (helpers to make a student, a cert,
  an enrolment with a given progress/status):
  - `test_request_creates_pending`
  - `test_request_is_idempotent_for_pending_and_approved` — status and `requested_at` unchanged
  - `test_request_after_reject_goes_back_to_pending` — new `requested_at` > old, `decided_at is None`
  - `test_state_is_earned_when_enrolment_earned` — voucher approved, enrolment earned → `'earned'`
  - `test_allowed_transitions` — pending→approve, pending→reject, approved→reset, rejected→reset, approved→earn
    (enrolment becomes earned with `earned_at` set; voucher stays approved); `decided_at` set/cleared as specified
  - `test_forbidden_transitions` — e.g. approve on approved, reject on rejected, reset on pending, earn on pending,
    unknown action `'delete'` → `ActionNotAllowed`, nothing changed
  - `test_earned_is_final` — on an earned row every action raises `ActionNotAllowed`
  - `test_existing_request_not_rechecked` — progress set to 50 after approval → earn still works
- [ ] **Step 2:** `.venv/Scripts/python.exe manage.py test vouchers` (from `backend/`) → fails (app missing).
- [ ] **Step 3:** implement model, migration, services, settings entry, admin (list: student, certification, status,
  requested; filters status, certification; search student email).
- [ ] **Step 4:** `.venv/Scripts/python.exe manage.py test` → all pass.
- [ ] **Step 5:** commit `feat(vouchers): voucher requests model and rules in Django`.

### Task 2: Vouchers API and cancel guard

**Files:**
- Create: `backend/vouchers/{views,urls}.py`
- Modify: `backend/config/urls.py` (`path('api/vouchers/', include('vouchers.urls'))` before `path('api/', …)`),
  `backend/courses/views.py` (`CancelView`), `backend/courses/tests.py`, `backend/vouchers/tests.py`

**Interfaces:**
- Consumes: Task 1 services; `whitetest.services.has_passed`, `is_available`.
- Produces (HTTP), exactly the spec's API tables:
  - `GET /api/vouchers/` → `[{certification, progress, voucher, whiteTest}]`
  - `POST /api/vouchers/<cert_id>/request/` → `{}` | 404 | 403 (two messages, progress checked first)
  - `GET /api/vouchers/admin/?filter=…` → `{rows: [{id, status, requestedAt, student: {email, firstname, lastname}, certification: {code, name, provider}}], counts: {all, pending, approved, rejected, earned}}`
  - `POST /api/vouchers/admin/<id>/` `{action, password?}` → `{}` | 404 | 400

- [ ] **Step 1: Write tests, class `VoucherApiTests`** (CSRF client as in `contact/tests.py`; PCAP with 5 active
  questions; student at 100 % who passed — create a passed `whitetest.Attempt` directly):
  - `test_student_list` — rows only for progress ≥ 100; `whiteTest` passed / not_passed / unavailable (cert with 4
    questions); `voucher` null then `'pending'` after a request
  - `test_student_list_keeps_rows_with_requests` — progress dropped to 50 with an approved request → row present
  - `test_student_list_shows_earned` — earned enrolment without any request → row with `voucher: 'earned'`
  - `test_request_refused_when_not_eligible` — progress 99 → 403 "Finish every video to request a voucher."; not
    passed → 403 "Pass the white test before requesting a voucher."; unknown cert → 404; no row created
  - `test_admin_list_filters_and_counts` — one row in each state incl. earned; each filter returns only its rows;
    counts correct; `filter=bogus` → all; newest `requested_at` first
  - `test_approve_needs_password` — correct password → approved; then `test_approve_wrong_password` — wrong and empty
    → 400 "Incorrect admin password — the voucher was not approved.", still pending
  - `test_admin_action_not_allowed` — reset on pending → 400 "This request cannot be changed that way."; unknown action → same
  - `test_admin_unknown_id` — 404 "Voucher request not found."
  - `test_earn_marks_enrolment` — approved → earn → enrolment earned; `GET /api/certifications/mine/` shows it earned
  - `test_permissions` — student on admin endpoints and admin on student endpoints → 403; anonymous → 403
- [ ] **Step 2: Write the cancel tests in `courses/tests.py`:** `test_cancel_blocked_by_pending_or_approved` (400 with
  the message; enrolment and request still there) and `test_cancel_with_rejected_request_deletes_it`.
- [ ] **Step 3:** run → new tests fail.
- [ ] **Step 4:** implement views, urls, the `CancelView` guard.
- [ ] **Step 5:** `.venv/Scripts/python.exe manage.py test` → all pass.
- [ ] **Step 6:** commit `feat(vouchers): vouchers API in Django, cancel blocked by an open request`.

### Task 3: Frontend and docs

**Files:**
- Modify: `frontend/src/api/vouchers.ts`, `frontend/src/api/index.ts` (exports if types change),
  `frontend/src/pages/portal/FinalExams.tsx`, `frontend/src/pages/admin/AdminVouchers.tsx`, `docs/PROJECT.md`
  (step status + Vouchers API table)

**Interfaces:**
- Consumes: Task 2 endpoints.
- Produces: `vouchers.listReady()`, `request(certId)`, `listAll(filter)`, `setStatus(id, action, adminPassword?)`;
  `VoucherState = VoucherStatus | 'earned'`; `ReadyCourse.voucher: VoucherState | null`,
  `ReadyCourse.whiteTest: 'passed' | 'not_passed' | 'unavailable'`; `VoucherFilter` adds `'earned'`; `VoucherAction`
  adds `'earn'`; `AdminVoucherRow.status: VoucherState`. `setStatus` returns `{ mailto }` built with the existing
  `buildMailto` from the row data after a successful approve (the page passes the row or the function looks it up —
  builder's choice), `null` otherwise.

- [ ] **Step 1:** rewrite `vouchers.ts` on `request` from `http.ts`; mock voucher code removed from it (the mock
  `voucherRequests` table stays for `stats.ts`).
- [ ] **Step 2:** `FinalExams.tsx`: request button only when `whiteTest === 'passed'` and voucher null or rejected;
  "Pass the white test first" linking `/white-test/<id>`; "White test not available yet"; earned row (trophy seal,
  "Certification earned" tag, disabled "Certification earned" button). Voucher state wins over the white-test line.
- [ ] **Step 3:** `AdminVouchers.tsx`: Earned chip + count, Earned tag, "Mark as earned" on approved rows (next to
  Reset), no buttons on earned rows; Decline still sends `reject`.
- [ ] **Step 4:** check how the certifications page shows a cancel error (`certifications.ts` cancel + its page) and
  make sure the new 400 message reaches the student.
- [ ] **Step 5:** `npm run build` and `npm run lint` in `frontend/` → clean; backend suite still green.
- [ ] **Step 6:** manual check over HTTP on :8088 (Docker; start Docker Desktop first; if the image build fails for
  network reasons, copy code into the running containers as last time and say so): user2 (100 % PCAP) — Final Exams
  shows "Pass the white test first"; pass the white test via the API; request → pending; admin (see
  `seed_demo_users.py`) approves with password → approved; mark earned → student's My Certifications shows earned;
  cancel attempt on a pending/approved course → message.
- [ ] **Step 7:** commit `feat(frontend): vouchers pages call Django, earned and white-test states`.
