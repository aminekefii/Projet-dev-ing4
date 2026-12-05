# Exam vouchers on Django — design

Date: 2026-12-05 · Status: draft (builder check done)

## Why

Step 2 (backend gaps vs the PHP project) continues with vouchers: the student's Final Exams page and the admin's
Vouchers page still run on the browser mock. v1 (`../Project/final-exams.php`, `admin-vouchers.php`) let a student ask
for an exam voucher once a course was at 100 %, and an admin approve / reject / reset it. v2 adds two things:

- the **white test gate** (user decision, white test design 2026-12-05): a voucher only for a certification whose
  white test the student has passed;
- **"earned"** (user decision): nothing in v1 or v2 ever marks a certification as obtained, so "Earned" on My
  Certifications and the profile's earned count are always 0. After the real exam, the admin marks the certification
  earned from its approved voucher.

## Goals

- Student: Final Exams lists every certification with progress 100 %. **Request voucher** only when the white test
  is passed; otherwise the row says "Pass the white test first" (link to the white test) or "White test not available
  yet" (bank under 5 questions). Statuses as v1 (requested / approved "Voucher issued" / rejected "Request again") plus
  **earned** ("Certification earned").
- v1's "Request again" bug fixed: re-requesting after a rejection puts the request back to pending.
- Admin: list with filters **All / Pending / Approved / Rejected / Earned** and counts; **Approve** (pending only,
  re-enter own password, then the v1 "Compose voucher email" mailto), **Decline** (pending only), **Reset to pending**
  (approved or rejected), **Mark as earned** (approved only, no password). Earned is final on this page.
- One request per student and certification (as v1). The server re-checks every rule.
- Voucher code stays out of the app (user decision): the email keeps "[INSERT VOUCHER CODE]" for the admin to fill in.

## Non-goals

- Storing voucher codes, sending email from the server, notifying the student in the app.
- Dashboards / stats (next feature): the admin dashboard and stats pages keep reading the mock until then, so their
  voucher counts show 0 in the meantime (accepted).
- Undoing "earned" from the Vouchers page (the Django admin can fix a mistake).

## Approaches

1. **New `vouchers` app; "earned" stored only on the enrolment (chosen).** `VoucherRequest` has pending / approved /
   rejected. "Mark as earned" sets `Enrolment.status = 'earned'` and `earned_at`; pages show "earned" whenever the
   enrolment is earned. One source of truth: My Certifications, the profile and later stats already read the enrolment.
2. Same app, "earned" as a fourth voucher status, enrolment updated at the same time: simpler page code, but the same
   fact in two places that can disagree (e.g. after an edit in the Django admin).
3. Vouchers inside the `courses` app: one app fewer, but `courses` is already the biggest and every other feature has
   its own app. Dropped.

## Design

### Model (`backend/vouchers/`)

- `VoucherRequest`: `user` (FK user, cascade), `certification` (FK `courses.Certification`, cascade), `status`
  (`pending` / `approved` / `rejected`, default pending), `requested_at` (set on create and when a rejected request is
  sent again), `decided_at` (null; set by approve / decline, cleared by reset). Unique (`user`, `certification`).
  Registered in the Django admin (list: student, certification, status, requested; filters status, certification).

### Derived state

`state` of a request = `'earned'` if the student's enrolment for that certification has `status = 'earned'`, otherwise
the voucher `status`. Filters, counts, tags and allowed actions all use `state`.

### Rules

- **Eligible to request** = enrolment with `progress >= 100` **and** `whitetest.services.has_passed(user, cert)`.
- Request when no row → create pending. Pending or approved → unchanged (no error, as v1). Rejected → pending, new
  `requested_at`, `decided_at` cleared. Already earned → unchanged.
- Admin actions by current `state`: approve and decline only from `pending`; reset only from `approved` or `rejected`;
  earn only from `approved`. Anything else → 400 "This request cannot be changed that way.".
- Earn: sets the enrolment's `status='earned'`, `earned_at=now`. The enrolment always exists for an approved request
  (cancelling is blocked, see below); if it is somehow missing → 400 "This request cannot be changed that way.".
- **Eligibility is checked when the student asks, only.** If progress later drops below 100 % (an admin adds videos),
  an existing request is left alone: approve / reset / earn do not re-check progress or the white test.
- Approve checks the password with `request.user.check_password(...)` on the server, in the same request.

### API

Student (`IsStudent`, "You do not have access to this page."):

| Method & path | Returns |
|---|---|
| `GET /api/vouchers/` | list of `{certification (cert_json), progress, voucher: 'pending'\|'approved'\|'rejected'\|'earned'\|null, whiteTest: 'passed'\|'not_passed'\|'unavailable'}` for the student's enrolments with progress ≥ 100 **or** an existing voucher request **or** status earned, newest enrolment first. `voucher` is the derived state (`'earned'` also when there is no request but the enrolment is earned). `whiteTest`: passed if `has_passed`; else unavailable if not `whitetest.services.is_available(cert)`; else not_passed. The page shows the voucher state first: the white-test line only matters when `voucher` is null or `'rejected'`. |
| `POST /api/vouchers/<cert_id>/request/` | 200 `{}`; 404 "Certification not found."; 403 "Finish every video to request a voucher." (progress < 100 or not enrolled); 403 "Pass the white test before requesting a voucher." |

Admin (`IsAdmin` from `contact/views.py`):

| Method & path | Returns |
|---|---|
| `GET /api/vouchers/admin/?filter=all\|pending\|approved\|rejected\|earned` | `{rows: [{id, status (state), requestedAt, student: {email, firstname, lastname}, certification: {code, name, provider}}], counts: {all, pending, approved, rejected, earned}}`, newest `requested_at` first; unknown filter → all (as v1). |
| `POST /api/vouchers/admin/<id>/` body `{action: 'approve'\|'reject'\|'reset'\|'earn', password?}` (`reject` is the wire name; the button says "Decline") | 200 `{}`; 404 "Voucher request not found."; 400 "Incorrect admin password — the voucher was not approved." (approve, wrong or empty password); 400 "This request cannot be changed that way."; 400 for an unknown action (same message). |

CSRF on POST. Approve and earn run in a transaction with the request row locked.

### Cancelling an enrolment (courses app)

**User decision: cancelling is blocked while a voucher request is pending or approved.** `CancelView` (in-progress
enrolments only) returns 400 "You have a voucher request for this certification, so it can't be cancelled." in that
case and deletes nothing. With a rejected request, the cancel goes ahead and deletes that request too. Earned
enrolments still cannot be cancelled (unchanged).

### Frontend

- `vouchers.ts` calls Django with `request` from `http.ts`. `listReady()`, `request(certId)`, `listAll(filter)`,
  `setStatus(id, action, adminPassword?)` keep their names. `VoucherAction` gains `'earn'`, `VoucherFilter` gains
  `'earned'`, a voucher state type adds `'earned'`. `ReadyCourse` gains `whiteTest`. The mailto is still built in the
  browser (existing `buildMailto`) from the row's student and certification after a successful approve.
- `FinalExams.tsx`: request button only when `whiteTest === 'passed'`; "Pass the white test first" with a link to
  `/white-test/<id>`; "White test not available yet"; earned row ("Certification earned", trophy seal). Page copy as v1.
- `AdminVouchers.tsx`: Earned filter chip and tag; "Mark as earned" button on approved rows; no buttons on earned rows.
- Mock: the student and admin voucher functions leave the mock. The mock `voucherRequests` table stays until the
  dashboards step, because `stats.ts` still reads it.

### Docs

`docs/PROJECT.md`: step status + Vouchers API table.

## Calls made by Claude (not discussed)

- Request after a rejection moves the request to the top of the admin list (new `requested_at`).
- Requesting while not eligible is now an explicit 403 with a message (v1 and the mock ignored it silently).
- The "Compose voucher email" link appears only right after approving, as v1 (no resend on approved rows).
- "Mark as earned" needs no password.
- No demo voucher seed (the mock had none either).

## Left to the builder

Test layout, serializer vs plain dicts, exact admin layout, CSS for the new tags (reuse `fe-tag` variants).
