# Dashboards and statistics on Django — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The student dashboard, admin dashboard and admin statistics pages read live counts from Django instead of the browser mock.

**Architecture:** A new read-only `stats` Django app with three `GET` endpoints, one per page, counting with the ORM. A small helper in `whitetest.services` closes expired attempts first so "ready for the exam" is correct. `frontend/src/api/stats.ts` calls the endpoints and keeps its exported types, so the pages do not change.

**Tech Stack:** Django 6 + DRF (`APIView`, `APITestCase`), React + TypeScript (Vite).

**Spec:** `docs/superpowers/specs/2026-12-05-stats-backend-design.md`

## Global Constraints

- Ready for the exam = `progress >= 100` AND `status = 'in_progress'` AND a white-test `Attempt` with `passed=True` for the same user and certification.
- Students = users whose `role` is `'student'` (superusers and members of the `admin` group excluded).
- JSON keys are camelCase and match the existing interfaces in `frontend/src/api/stats.ts` exactly.
- Permissions: reuse `courses.views.IsStudent` and `contact.views.IsAdmin`; error message stays "You do not have access to this page.".
- Run backend commands from `backend/` with the venv: `.venv/Scripts/python manage.py ...`.
- Code comments in the backend are in French (project style); user-facing text in English.

## Review Focus

- An attempt that expired with a passing score but was never closed: it must count as passed (tests in Tasks 1 and 2).
- An admin who is also enrolled somewhere must not appear in `students`, and a student's dashboard must never include another student's enrolments (Task 2 tests).
- Certifications with zero enrolments still appear in `top` when fewer than 5 have enrolments; `barPct` never divides by zero (Task 2 test with no enrolments: every `count` 0, every `barPct` 0).
- A student with no first name: `displayName` falls back to the email local part (Task 2 test).
- A visitor (not signed in) on any stats endpoint gets 401/403, never a 500 (Task 2 test).

---

### Task 1: Close every expired white-test attempt

**Files:**
- Modify: `backend/whitetest/services.py` (next to `close_expired`)
- Test: `backend/whitetest/tests.py`

**Interfaces:**
- Produces: `close_all_expired(now=None) -> int` in `whitetest.services` — finishes every open attempt whose deadline is past (via `finish(attempt, deadline(attempt))`), returns how many it closed.

- [ ] **Step 1: Write the failing tests** (use the existing helpers `make_student`, `make_cert`, `add_questions`, `services.draw_attempt`, `backdate`, `answer`)

```python
def test_close_all_expired_closes_only_expired(self):
    cert = make_cert(); add_questions(cert, 20)
    old = services.draw_attempt(make_student('a@x.de'), cert)
    answer(old, 20); backdate(old, 601)
    fresh = services.draw_attempt(make_student('b@x.de'), cert)
    self.assertEqual(services.close_all_expired(), 1)
    old.refresh_from_db(); fresh.refresh_from_db()
    self.assertTrue(old.passed)
    self.assertEqual(old.submitted_at, old.started_at + timedelta(seconds=600))
    self.assertIsNone(fresh.submitted_at)

def test_close_all_expired_twice_is_harmless(self):
    # second call closes nothing
```

- [ ] **Step 2: Run** `.venv/Scripts/python manage.py test whitetest` — Expected: the two new tests FAIL (`AttributeError: close_all_expired`).
- [ ] **Step 3: Implement `close_all_expired(now=None) -> int`.** In one `transaction.atomic()`, `select_for_update()` the open attempts with `started_at <= now - TIME_LIMIT_SECONDS`, re-check `submitted_at is None` on each, `finish` it. Prefetch `items` to avoid one query per item.
- [ ] **Step 4: Run** `.venv/Scripts/python manage.py test whitetest` — Expected: all PASS.
- [ ] **Step 5: Commit** `git commit -m "feat(whitetest): close every expired attempt in one call"`

---

### Task 2: `stats` app with the three endpoints

**Files:**
- Create: `backend/stats/__init__.py`, `backend/stats/apps.py` (`StatsConfig`, `name = 'stats'`), `backend/stats/services.py`, `backend/stats/views.py`, `backend/stats/urls.py`, `backend/stats/tests.py`
- Modify: `backend/config/settings.py` (`'stats'` after `'vouchers'` in `INSTALLED_APPS`), `backend/config/urls.py` (`path('api/stats/', include('stats.urls'))` before `path('api/', ...)`)

**Interfaces:**
- Consumes: `whitetest.services.close_expired(user, certification)`, `close_all_expired()` (Task 1).
- Produces (in `stats/services.py`, each returns a plain `dict` with the camelCase keys below):
  - `student_dashboard(user) -> dict` — `displayName, email, earned, inProgress, examReady`
  - `admin_dashboard() -> dict` — `pendingVouchers, students, enrolments, unreadMessages`
  - `admin_stats() -> dict` — `students, catalogSize, enrolments, inProgress, earned, examReady, vouchers, pendingVouchers, top` (`top`: list of `{code, name, provider, count, barPct}`)
  - Private helpers: `ready_enrolments(qs) -> QuerySet` (filters `progress__gte=100`, `status='in_progress'`, `Exists(Attempt passed=True, same user + certification)`), `student_users() -> QuerySet` (excludes `is_superuser=True` and `groups__name=ADMIN`).
- URLs (`stats/urls.py`): `dashboard/` → `StudentDashboardView` (`IsStudent`), `admin-dashboard/` → `AdminDashboardView` (`IsAdmin`), `admin/` → `AdminStatsView` (`IsAdmin`). Each view: `return Response(services.<fn>(...))`.

- [ ] **Step 1: Write the failing tests** in `stats/tests.py` (`APITestCase`; helpers `make_student(email, first_name='')`, `make_admin(email)` = user + `admin` group, `make_cert(code)`, `enrol(user, cert, progress, status)`, `passed_attempt(user, cert)` = `Attempt.objects.create(..., submitted_at=now, correct_count=20, passed=True)`). Fixture in `setUp`: student S enrolled in A (earned, 100), B (in_progress, 100, passed attempt), C (in_progress, 100, no attempt), D (in_progress, 40); student T enrolled in B (in_progress, 100, passed); an admin enrolled in A; vouchers: S/B pending, T/B approved, S/A rejected; messages: 2 unread, 1 read.

```python
def test_student_dashboard_counts_own_enrolments(self):
    self.client.force_authenticate(self.s)
    r = self.client.get('/api/stats/dashboard/')
    self.assertEqual(r.status_code, 200)
    self.assertEqual(r.json(), {'displayName': 'Sarra', 'email': 's@x.de', 'earned': 1, 'inProgress': 3, 'examReady': 1})

def test_display_name_falls_back_to_email(self):   # T has no first name -> displayName 't'
def test_exam_ready_counts_expired_passing_attempt(self):
    # C gets an open attempt, answered all correct, started 601 s ago -> examReady becomes 2 for S
def test_earned_at_100_with_pass_is_not_ready(self):   # add a passed attempt on A: S examReady stays 1
def test_admin_dashboard(self):
    # {'pendingVouchers': 1, 'students': 2, 'enrolments': 6, 'unreadMessages': 2}
def test_admin_stats(self):
    # students 2, catalogSize 4, enrolments 6, inProgress 4, earned 2, examReady 2, vouchers 3, pendingVouchers 1
    # top codes in order A, B, C, D (count desc, then code); counts 2, 2, 1, 1; barPct 100, 100, 50, 50
def test_top_limited_to_five_includes_zero_enrolment_certs(self):
    # 6 certs total: len(top) == 5, the 5th has count 0
def test_top_with_no_enrolments_has_zero_bars(self):   # all Enrolment deleted: every count 0, every barPct 0
def test_student_gets_403_on_admin_endpoints(self):
def test_admin_gets_403_on_student_dashboard(self):
def test_visitor_is_refused_everywhere(self):   # status in (401, 403) for all three URLs
```

(Use `ContactMessage` with the fields its model requires; `status='unread'` / `'read'`.)

- [ ] **Step 2: Run** `.venv/Scripts/python manage.py test stats` — Expected: FAIL (no module / 404).
- [ ] **Step 3: Create the app, settings and URL entries; implement `services.py` and `views.py` per the Interfaces.** `student_dashboard` calls `close_expired(user, e.certification)` for the student's in-progress enrolments at 100 % before counting; `admin_stats` calls `close_all_expired()` first. `top`: `Certification.objects.annotate(count=Count('enrolments')).order_by('-count', 'code')[:5]`; `barPct = round(100 * count / max(1, top[0].count))`. `displayName`: `user.first_name or user.email.split('@')[0] or user.email`.
- [ ] **Step 4: Run** `.venv/Scripts/python manage.py test` — Expected: whole backend suite PASS.
- [ ] **Step 5: Commit** `git commit -m "feat(stats): dashboards and statistics API in Django"`

---

### Task 3: Frontend reads the stats API

**Files:**
- Modify: `frontend/src/api/stats.ts`

**Interfaces:**
- Consumes: `request<T>(method, url)` from `./http`; the endpoints of Task 2.
- Produces: unchanged exports `dashboard()`, `adminDashboard()`, `adminStats()` and types `StudentDashboard`, `AdminDashboard`, `TopCert`, `AdminStats`.

- [ ] **Step 1: Replace the three function bodies** with `http<T>('GET', '/api/stats/dashboard/')`, `'/api/stats/admin-dashboard/'`, `'/api/stats/admin/'`. Remove the imports of `db`, `messages.list`, `delay`, `requireRole`. Header comment: "Dashboards and statistics: everything comes from Django (/api/stats/)."
- [ ] **Step 2: Run** in `frontend/`: `npm run build` and `npm run lint` — Expected: both succeed, no new warnings.
- [ ] **Step 3: Check against the local backend** (`runserver` + `npm run dev`, or Docker after a rebuild): student dashboard shows the counts; admin dashboard and Statistics show voucher counts > 0 with the demo data. If the browser check is deferred by the user, say so in the hand-off.
- [ ] **Step 4: Commit** `git commit -m "feat(frontend): dashboards and statistics call Django"`

Not in this plan: the mock's `voucherRequests` table, `refreshMirror` and its "dashboard still reads the mock" comment in `vouchers.ts` — removed in the next step (delete the frontend mock).
