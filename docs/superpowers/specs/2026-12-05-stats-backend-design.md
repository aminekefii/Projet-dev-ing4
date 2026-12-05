# Dashboards and statistics on Django — design

Date: 2026-12-05 · Status: approved (short design)

## Why

Step 2 (backend gaps vs the PHP project) continues with the last pages still on the browser mock: the student
dashboard, the admin dashboard and the admin statistics page (v1: `dashboard.php`, `admin-dashboard.php`,
`admin-stats.php`). They read `frontend/src/api/stats.ts`, which counts rows in the mock tables, so the voucher counts
show 0 and enrolments made on Django are not counted. After this step the mock can be deleted.

## Goals

- The three pages show live counts from Django, with the same fields and look as today.
- **Ready for the exam** (user decision) = progress 100 % **and** white test passed, so it matches the moment the
  student can ask for a voucher. Builder's call: an already **earned** certification is not counted as ready.
- **Students** = users whose role is student (admins excluded; v1 counted every user).
- Students only see their own numbers; the admin endpoints are admin-only (403 for students, 401/403 for visitors).

## Non-goals

- White-test statistics (pass rate, attempts): v1 had none (user agreed).
- Changing the pages' look or adding charts.
- Removing the mock's `voucherRequests` table and the rest of the mock: next step ("delete the frontend mock").
- Django admin (`/django-admin/`) is not touched.

## Approaches

1. **New `stats` app, one read-only endpoint per page (chosen).** Each page gets its numbers in one request; counting is
   done by the database.
2. Build the counts in the browser from the existing lists (enrolments, vouchers, messages). Rejected: several requests
   per page, loads every row just to count it, and no existing endpoint lists all students.
3. Put the endpoints in `courses`. Rejected: the stats read from five apps (accounts, courses, vouchers, contact,
   whitetest); a separate app keeps `courses` from depending on all of them.

## Design

Endpoints (all `GET`, JSON, camelCase keys matching the current `stats.ts` interfaces):

| URL | Permission | Body |
|---|---|---|
| `/api/stats/dashboard/` | `IsStudent` | `displayName`, `email`, `earned`, `inProgress`, `examReady` |
| `/api/stats/admin-dashboard/` | `IsAdmin` | `pendingVouchers`, `students`, `enrolments`, `unreadMessages` |
| `/api/stats/admin/` | `IsAdmin` | `students`, `catalogSize`, `enrolments`, `inProgress`, `earned`, `examReady`, `vouchers`, `pendingVouchers`, `top` |

- `displayName`: first name, else the part of the email before `@`, else the email (same rule as the mock).
- `earned` / `inProgress`: `Enrolment.status`. `enrolments`: all enrolments.
- `examReady`: enrolments with `progress >= 100`, `status = in_progress`, and a passed white-test `Attempt` for the same
  user and certification. Expired attempts that were never closed are closed first (`whitetest.services.close_expired`)
  so a passing expired attempt counts — student endpoint: for the student's 100 % enrolments; admin endpoint: for every
  open attempt past its deadline (a helper in `whitetest.services` closing all expired attempts).
- `vouchers` / `pendingVouchers`: `VoucherRequest` total / `status = pending` (an earned voucher keeps its stored
  status, approved).
- `unreadMessages`: `ContactMessage.status = unread`.
- `top`: top 5 certifications by enrolment count, ties by code, certifications with 0 enrolments included (as v1's LEFT
  JOIN); each row `code`, `name`, `provider`, `count`, `barPct` (count / highest count × 100, rounded; highest at least 1).

Frontend: `stats.ts` calls the three endpoints through the existing HTTP helper (no mock, no `delay`), keeping its
exported types so the pages do not change. The `unreadMessages` call to `messages.list` goes away.

Tests (Django): each count with a small fixture (earned, in progress, 100 % with and without a passed test, an earned
100 %, an expired passing attempt, vouchers in each status, unread/read messages, an admin user not counted as a
student), the top-5 order and ties, own-numbers-only for students, and 403/401 on the admin endpoints.

## Left to the builder

Query shape (annotations/subqueries vs a few `count()` calls), file layout inside the app, test fixture helpers.
