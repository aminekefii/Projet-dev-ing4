# Messages on Django — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Contact-form messages and the admin inbox are stored and served by Django instead of the browser mock.

**Architecture:** New Django app `contact` (model `ContactMessage`, DRF `APIView`s, URLs under `/api/messages/`),
same style as `courses`. `frontend/src/api/messages.ts` switches to `request()` from `http.ts`; pages are untouched.

**Tech Stack:** Django 6, DRF 3.18, React 19 + TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-04-messages-backend-design.md`

## Global Constraints

- Error bodies are `{"detail": "<message>"}`; copy exactly: "Please fill in all fields.", "Please enter a valid email address.", "Message not found.", "You do not have access to this page."
- Validation order (v1): empty field check first, then email.
- Cut lengths: name 100, surname 100, email 255 (after trimming).
- Signed-in **student**: name/surname/email from the account (`first_name`, `last_name`, `email`); posted values ignored. Visitors and admins use posted values.
- Message JSON: `id, name, surname, email, message, status, submittedAt` (ISO).
- CSRF is enforced on every POST, including the public one.

## Review Focus

- Whitespace-only fields → "Please fill in all fields." (trim before checking). Test in Task 1.
- Student with empty `first_name` in the account → "Please fill in all fields." (v1 behaviour, the session value is empty). Test in Task 1.
- Missing JSON keys / non-string values (e.g. `{"message": 5}`) → 400, never 500. Test in Task 1.
- Unknown `filter` query value → treated as `all` (v1 ignores unknown values). Test in Task 1.
- Visitor (not signed in) calling an admin endpoint → 403, not a redirect. Test in Task 1.

---

### Task 1: Backend `contact` app

**Files:**
- Create: `backend/contact/{__init__,apps,models,admin,views,urls,tests}.py`, `backend/contact/migrations/0001_initial.py` (via makemigrations), `backend/contact/management/commands/seed_messages.py` (+ `__init__.py` files)
- Modify: `backend/config/settings.py` (add `'contact'` to `INSTALLED_APPS`), `backend/config/urls.py` (add `path('api/messages/', include('contact.urls'))`)

**Interfaces:**
- Produces (HTTP):
  - `POST /api/messages/` body `{name, surname, email, message}` → 201 `{}`; 400 detail
  - `GET /api/messages/?filter=all|unread|read` (admin) → 200 `{rows: Message[], counts: {all, unread, read}}`, rows newest first, `counts` always unfiltered
  - `GET /api/messages/<id>/` (admin) → 200 Message with `status: "read"` (saved); 404 "Message not found."
  - `POST /api/messages/<id>/mark-unread/` (admin) → 204 (also for unknown id)
  - `POST /api/messages/<id>/delete/` (admin) → 204 (also for unknown id)

- [ ] **Step 1: Write the failing tests** in `backend/contact/tests.py`, class `ContactTests(APITestCase)`, reusing the helper style of `courses/tests.py` (`APIClient(enforce_csrf_checks=True)`, `make_user`, `sign_in`, `post`; plus `sign_out` that logs out and re-fetches `/api/auth/csrf/`). Tests:
  - `test_visitor_sends_message`: visitor posts `{'name':' Sarra ','surname':'Ben Ali','email':'s@example.com','message':' Hi '}` → 201; one row, `name=='Sarra'`, `message=='Hi'`, `status=='unread'`.
  - `test_student_identity_comes_from_account`: student (first `Ali`, last `Test`, `student@tek-up.de`) posts name `X`, email `x@x.com` → stored `Ali`, `Test`, `student@tek-up.de`.
  - `test_student_without_first_name_gets_fill_in_error`: student with `first_name=''` → 400 "Please fill in all fields.".
  - `test_validation`: whitespace-only message → "Please fill in all fields."; `email: 'nope'` → "Please enter a valid email address."; `{}` → "Please fill in all fields."; `{'name':'a','surname':'b','email':'a@b.co','message':5}` → 400; no rows created.
  - `test_lengths_are_cut`: name of 150 chars → stored length 100.
  - `test_csrf_required`: post without the header → 403.
  - `test_admin_list_and_filter`: 2 messages (one read); `GET ?filter=unread` → 1 row, `counts == {'all':2,'unread':1,'read':1}`; `?filter=bogus` → 2 rows, newest first; row keys == `{'id','name','surname','email','message','status','submittedAt'}`.
  - `test_open_marks_read`: GET detail → `status=='read'` in body and DB; GET `/api/messages/999/` → 404 "Message not found.".
  - `test_mark_unread_and_delete`: mark-unread → 204, DB `unread`; delete → 204, row gone; delete `999` → 204.
  - `test_admin_endpoints_need_admin`: as student and as visitor, list/detail/mark-unread/delete → 403.

- [ ] **Step 2: Run to verify they fail**
  Run: `.venv\Scripts\python manage.py test contact`  Expected: error, module `contact` not found.

- [ ] **Step 3: Implement**
  - `ContactMessage` fields: `name` CharField(100), `surname` CharField(100), `email` CharField(255), `message` TextField, `status` CharField(10, choices unread/read, default `unread`, `db_index=True`), `submitted_at` DateTimeField(auto_now_add, `db_index=True`); `Meta.ordering = ['-submitted_at', '-id']`. Register in admin with `list_display`/`list_filter` on status.
  - `IsAdmin` permission (`request.user.is_authenticated and request.user.role == ADMIN`, message "You do not have access to this page.").
  - `MessagesView(APIView)`: `get_permissions` → `AllowAny` for POST, `IsAdmin` for GET. POST must still enforce CSRF for visitors: use an authentication class that always runs `enforce_csrf` (subclass `SessionAuthentication`; override `authenticate` to call `self.enforce_csrf(request)` even when no user is signed in).
  - Values: `str(value).strip()` only when `isinstance(value, str)`, else `''`. Email check: `django.core.validators.validate_email`.
  - `MessageDetailView` (GET), `MarkUnreadView` (POST), `DeleteMessageView` (POST), all `IsAdmin`.
  - `seed_messages` command: `get_or_create` the Sarra Ben Ali message from `frontend/src/api/fixtures.ts` (text `"Hello,\nI would like to know when the next PCAP exam session is planned.\nThank you."`).
  - `makemigrations contact`.

- [ ] **Step 4: Run to verify they pass**
  Run: `.venv\Scripts\python manage.py test` Expected: all tests OK (20 existing + new). `makemigrations --check --dry-run` → "No changes detected".

- [ ] **Step 5: Commit** `feat(contact): contact messages API (form + admin inbox) in Django`

### Task 2: Frontend uses the API + docs

**Files:**
- Modify: `frontend/src/api/messages.ts`, `frontend/src/api/stats.ts` (`adminDashboard`), `docs/PROJECT.md`

**Interfaces:**
- Consumes: Task 1 endpoints; `request<T>(method, url, body?)` from `frontend/src/api/http.ts`.
- Produces: unchanged exports `send(form)`, `list(filter)`, `get(id)`, `remove(id)`, `markUnread(id)` and types `ContactForm`, `MessageFilter`, `MessageList`.

- [ ] **Step 1:** Replace each mock function body with the matching `request()` call; drop mock imports that become unused.
- [ ] **Step 2:** In `adminDashboard()`, set `unreadMessages` from `(await messages.list('unread')).counts.unread` (import `list` from `./messages`); keep the other fields on the mock.
- [ ] **Step 3: Verify** `npx tsc -b` and `npx oxlint` clean; manual check with Django running: send a message from `/contact` signed out, see it in `/admin/messages` as admin, open it (becomes read), mark unread, delete; dashboard unread count follows.
- [ ] **Step 4:** `docs/PROJECT.md`: new step 8 (contact app, `seed_messages`, tests count), add the 5 endpoints to the API section, update "Next steps".
- [ ] **Step 5: Commit** `feat(frontend): contact form and admin inbox call Django`
