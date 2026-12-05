# Authenticator App (sign-up and password reset) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** New students confirm a TOTP authenticator app at sign-up (or at their next sign-in), and any student with a confirmed authenticator can reset a forgotten password with email + 6-digit code.

**Architecture:** A new `accounts.Authenticator` model and an `accounts/totp.py` service (secret, QR code, code checking with lock and anti-reuse) behind four DRF endpoints; the pending setup is tied to the browser by the session key `pending_setup_user`. React gets one setup page and one forgot-password page; the QR code comes from Django as an SVG data URI.

**Tech Stack:** Django 6.1 + DRF, `pyotp`, `qrcode` (SVG factory, no Pillow), React 19 + TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-05-authenticator-design.md`

## Global Constraints

- Code asked only at account creation and password reset; sign-in stays email + password.
- Admins (`User.role == 'admin'`: superuser or admin group) are never asked to set up an authenticator.
- TOTP: 6 digits, 30 s, accept current step ±1, never a step ≤ `last_used_step`.
- 5 wrong codes for one account → refused for 15 minutes; a correct code resets the counter.
- Per-IP limit: DRF throttle 10 requests/minute on the confirm and reset endpoints.
- Issuer and QR label: `otpauth://totp/TEK-UP%20Certified%20Students:<email>?secret=<secret>&issuer=TEK-UP%20Certified%20Students`.
- Errors are `{"detail": "..."}`; CSRF on every POST (`csrf_protect` like the existing auth views); English UI text.
- Exact messages:
  - wrong code at setup: `That code is not correct. Check the app and try again.`
  - locked: `Too many attempts. Try again in 15 minutes.`
  - no pending setup on confirm: `Your setup session has expired. Sign in to continue.`
  - no pending setup on GET: `No authenticator setup in progress.`
  - login needs setup (409): `Set up your authenticator app to finish signing in.`
  - reset failure (any cause except a weak password): `The email or code is not correct.`
  - reset success: `Password changed. Sign in with your new password.`
- Pin `pyotp` and `qrcode` versions in `backend/requirements.txt`.

## Review Focus

1. A code typed with spaces ("123 456") → accepted (spaces stripped); letters or wrong length → wrong code, counted.
2. The same valid code sent twice (reset, then reset again) → second refused.
3. A suspended student (`is_active=False`) with a confirmed authenticator → reset gives the generic error, password unchanged.
4. Reset with the email in another case (`USER1@tek-up.de`) → works like sign-in.
5. Throttle state leaking between tests → every test class touching confirm/reset calls `cache.clear()` in `setUp`.

---

### Task 1: Authenticator model and TOTP service

**Files:**
- Modify: `backend/requirements.txt` (add `pyotp`, `qrcode` pinned to the versions pip installs)
- Modify: `backend/accounts/models.py` (model `Authenticator`)
- Create: `backend/accounts/migrations/0005_authenticator.py` (via `makemigrations`)
- Create: `backend/accounts/totp.py`
- Modify: `backend/accounts/admin.py` (register `Authenticator`: list user, confirmed_at, locked_until; `secret` excluded from the form)
- Test: `backend/accounts/tests_totp.py`

**Interfaces:**
- Produces:
  - `Authenticator(user: OneToOne(User, CASCADE, related_name='authenticator'), secret: CharField(32), confirmed_at: DateTime|null, last_used_step: BigInteger default 0, failed_attempts: SmallInteger default 0, locked_until: DateTime|null, created_at)`.
  - `totp.MAX_ATTEMPTS = 5`, `totp.LOCK_MINUTES = 15`, `totp.ISSUER = 'TEK-UP Certified Students'`.
  - `totp.has_confirmed(user) -> bool`.
  - `totp.start_setup(user) -> Authenticator`: returns the existing unconfirmed row, else creates one with `pyotp.random_base32()`.
  - `totp.setup_payload(auth: Authenticator) -> dict`: `{'email': user.email, 'qrSvg': 'data:image/svg+xml;base64,...', 'secret': auth.secret}`.
  - `totp.check_code(auth, code: str, now=None) -> str`: `'ok' | 'wrong' | 'locked'`; saves the row.

- [ ] **Step 1: Write the failing tests** in `accounts/tests_totp.py` (`TestCase`), using `pyotp.TOTP(secret).at(when)` to make codes:
  - `test_start_setup_reuses_unconfirmed_secret`: two calls → same row, same 32-char secret.
  - `test_payload_has_qr_data_uri_and_otpauth_label`: `qrSvg` starts with `data:image/svg+xml;base64,`; decoding it gives an `<svg`; `pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=ISSUER)` equals the URI built by the service (expose `totp.provisioning_uri(auth)`).
  - `test_check_code_accepts_current_and_neighbour_steps`: codes at `now`, `now-30s`, `now+30s` each `'ok'` on fresh rows.
  - `test_check_code_strips_spaces`: `'123 456'` form of a valid code → `'ok'`.
  - `test_code_cannot_be_reused`: same valid code twice → `'ok'`, then `'wrong'`.
  - `test_five_wrong_codes_lock_for_fifteen_minutes`: 5 × `'000000'`-style wrong codes → 5th returns `'wrong'`, 6th (even valid) `'locked'`; at `now + 15 min + 1 s` a valid code → `'ok'` and `failed_attempts == 0`.
  - `test_non_digit_code_is_wrong_and_counted`: `'abcdef'` → `'wrong'`, `failed_attempts == 1`.
- [ ] **Step 2: Run** `.venv/Scripts/python manage.py test accounts.tests_totp` — Expected: ImportError / failures.
- [ ] **Step 3: Implement** model, migration, `totp.py` (step = `int(now.timestamp()) // 30`; compare with `pyotp.TOTP.at(...)` for steps `s-1..s+1` greater than `last_used_step`; QR via `qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage)` written to bytes then base64), admin registration, requirements (`pip install pyotp qrcode` then pin).
- [ ] **Step 4: Run** the same tests — Expected: OK.
- [ ] **Step 5: Commit** `feat(accounts): Authenticator model and TOTP service`.

### Task 2: Sign-up with authenticator setup

**Files:**
- Modify: `backend/accounts/views.py` (`RegisterView`; new `AuthenticatorSetupView`, `AuthenticatorConfirmView`)
- Modify: `backend/accounts/urls.py` (`authenticator/setup/`, `authenticator/confirm/`)
- Modify: `backend/config/settings.py` (`REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'] = {'authenticator': '10/min'}`)
- Test: `backend/accounts/tests.py` (update register tests), `backend/accounts/tests_totp.py` (new class `SignupSetupTests`)

**Interfaces:**
- Consumes: Task 1 (`start_setup`, `setup_payload`, `check_code`).
- Produces:
  - `POST /api/auth/register/` → `201 {"setup": {...}}`, not signed in, `session['pending_setup_user'] = user.id`.
  - `GET /api/auth/authenticator/setup/` → `200 {"setup": {...}}` | `404`.
  - `POST /api/auth/authenticator/confirm/ {code}` → `200 <UserSerializer>` and signed in | `400` (messages in Global Constraints). Throttle scope `authenticator` (`ScopedRateThrottle`).
  - Helper in views: `pending_user(request) -> User | None`, `begin_setup(request, user) -> Response-ready dict`.

- [ ] **Step 1: Write the failing tests** (all classes call `cache.clear()` in `setUp`):
  - Update `test_register_creates_student_and_signs_in` → `test_register_creates_student_and_returns_setup`: 201, `r.data['setup']['email'] == 'sam@tek-up.de'`, `GET /api/auth/me/` → 403 (not signed in), user is in group `student`, has an unconfirmed `authenticator`.
  - `test_confirm_with_valid_code_signs_in`: register, then confirm with `pyotp.TOTP(secret).now()` → 200, `r.data['email'] == 'sam@tek-up.de'`, `me` → 200, `authenticator.confirmed_at` set, session no longer has `pending_setup_user`.
  - `test_confirm_with_wrong_code`: → 400 `That code is not correct. Check the app and try again.`; `me` → 403.
  - `test_confirm_without_pending_setup`: fresh client → 400 `Your setup session has expired. Sign in to continue.`
  - `test_confirm_locked_after_five_wrong_codes`: 5 wrong → 6th with a valid code → 400 `Too many attempts. Try again in 15 minutes.`
  - `test_setup_get_returns_pending_or_404`: after register → 200 same secret; fresh client → 404.
  - `test_confirm_is_throttled_per_ip`: 11 POSTs → the 11th returns 429.
  - Check the other register tests (duplicate email 409, field validation 400) still pass unchanged.
- [ ] **Step 2: Run** `.venv/Scripts/python manage.py test accounts` — Expected: the new/updated tests fail.
- [ ] **Step 3: Implement** the views (`csrf_protect`, `AllowAny`), URLs and throttle setting.
- [ ] **Step 4: Run** `.venv/Scripts/python manage.py test accounts` — Expected: OK.
- [ ] **Step 5: Commit** `feat(accounts): sign-up finishes with an authenticator code`.

### Task 3: Sign-in asks students without an authenticator to set one up

**Files:**
- Modify: `backend/accounts/views.py` (`LoginView`)
- Test: `backend/accounts/tests.py`, `backend/accounts/tests_totp.py` (class `LoginSetupTests`)

**Interfaces:**
- Consumes: Task 1, Task 2 helper `begin_setup`.
- Produces: `POST /api/auth/login/` → for a student without a confirmed authenticator and a correct password: `409 {"detail": "Set up your authenticator app to finish signing in.", "setup": {...}}`, not signed in, pending set. Admins and students with a confirmed authenticator → 200 as today. Wrong password → 401 unchanged.

- [ ] **Step 1: Write the failing tests:**
  - Update `test_login_logout_flow`: give the user a confirmed authenticator first (test helper `confirmed_authenticator(user)` in `tests_totp.py`, imported by `tests.py`); flow unchanged.
  - `test_student_without_authenticator_gets_setup`: 409, detail as above, `setup.email` matches, `me` → 403; then confirm with a valid code → 200 and `me` → 200.
  - `test_login_reuses_unconfirmed_secret`: two 409 logins → same `setup.secret`.
  - `test_admin_group_and_superuser_sign_in_without_authenticator`: user in group `admin` → 200; `create_superuser` → 200.
  - `test_wrong_password_still_401_without_setup_hint`: 401, no `setup` key.
- [ ] **Step 2: Run** `.venv/Scripts/python manage.py test accounts` — Expected: new tests fail.
- [ ] **Step 3: Implement** the branch in `LoginView` (`user.role != ADMIN and not totp.has_confirmed(user)`).
- [ ] **Step 4: Run** the whole backend suite `.venv/Scripts/python manage.py test` (other apps sign in with `force_login`, so they must stay green) — Expected: OK.
- [ ] **Step 5: Commit** `feat(accounts): students without an authenticator set it up at sign-in`.

### Task 4: Password reset with the authenticator code

**Files:**
- Modify: `backend/accounts/views.py` (new `PasswordResetView`), `backend/accounts/urls.py` (`password-reset/`)
- Test: `backend/accounts/tests_totp.py` (class `PasswordResetTests`)

**Interfaces:**
- Consumes: Task 1 (`check_code`, `has_confirmed`).
- Produces: `POST /api/auth/password-reset/ {email, code, password}` → `200 {"message": "Password changed. Sign in with your new password."}` | `400 {"detail": ...}`; throttle scope `authenticator`; not signed in afterwards.
- Order of checks (fixed, so a weak password never reveals whether the account exists and never consumes a code): (1) `password_validation.validate_password(password)` with no user → 400 Django message; (2) look up active user by email (case-insensitive) with a confirmed authenticator, else generic 400; (3) `check_code` — `'wrong'` or `'locked'` → generic 400; (4) `set_password`, save → 200.

- [ ] **Step 1: Write the failing tests** (`cache.clear()` in `setUp`; a student with `confirmed_authenticator`):
  - `test_reset_with_valid_code_changes_password`: 200 + message; old password no longer works, new one does (`check_password`); `me` → 403.
  - `test_reset_with_upper_case_email`: works.
  - `test_reset_generic_error_cases`: unknown email, wrong code, account without authenticator, suspended account (`is_active=False`) → each 400 `The email or code is not correct.`, password unchanged.
  - `test_reset_code_cannot_be_reused`: reset OK, then the same code again with another password → generic 400.
  - `test_reset_weak_password_is_refused_before_the_code`: password `'123'` → 400 with Django's "too short" message; the same code then still works for a strong password.
  - `test_reset_locked_after_five_wrong_codes`: 5 wrong → valid code → generic 400.
  - `test_reset_ends_other_sessions`: a second client signed in as the student (via `force_login`) → after reset, its `me` → 403.
- [ ] **Step 2: Run** `.venv/Scripts/python manage.py test accounts.tests_totp` — Expected: failures.
- [ ] **Step 3: Implement** the view and URL.
- [ ] **Step 4: Run** `.venv/Scripts/python manage.py test` — Expected: OK.
- [ ] **Step 5: Commit** `feat(accounts): reset a forgotten password with the authenticator code`.

### Task 5: Frontend pages

**Files:**
- Modify: `frontend/src/api/errors.ts` (`ApiError` gets `readonly data: unknown`, third constructor argument, default `null`)
- Modify: `frontend/src/api/http.ts` (`result()` passes the parsed body to `ApiError`)
- Modify: `frontend/src/api/auth.ts`, `frontend/src/api/types.ts`
- Modify: `frontend/src/auth/AuthProvider.tsx` and its context type (`frontend/src/auth/context.ts*`)
- Create: `frontend/src/pages/public/AuthenticatorSetup.tsx`, `frontend/src/pages/public/ForgotPassword.tsx`
- Modify: `frontend/src/pages/public/Signup.tsx`, `frontend/src/pages/public/Login.tsx`, `frontend/src/router.tsx`

**Interfaces:**
- Consumes: Tasks 2–4 endpoints.
- Produces:
  - `types.ts`: `interface AuthenticatorSetup { email: string; qrSvg: string; secret: string }`.
  - `auth.ts`: `register(form) -> Promise<AuthenticatorSetup>`; `login(email, password) -> Promise<PublicUser | { setup: AuthenticatorSetup }>` (409 turned into `{ setup }`); `pendingSetup() -> Promise<AuthenticatorSetup | null>` (404 → null); `confirmAuthenticator(code) -> Promise<PublicUser>`; `resetPassword(email, code, password) -> Promise<string>` (the message).
  - Auth context: `register` returns the setup without setting the user; new `confirmSetup(code) -> Promise<PublicUser>` sets the user; `login` returns `PublicUser | { setup }`.
  - Routes: `/signup/authenticator` (setup page) and `/forgot-password`, inside the public layout.
- Behaviour: Signup and Login navigate to `/signup/authenticator` with `state: { setup }`; the setup page uses `location.state.setup`, else `pendingSetup()`, else redirects to `/login`. It shows the steps ("Install Google Authenticator or Microsoft Authenticator, tap +, then scan this code"), `<img src={qrSvg}>`, the key in a monospace block, a 6-digit `inputMode="numeric"` field, errors from the API, and on success goes to `homeFor(user.role)`. Forgot-password page: email, code, new password + confirmation (mismatch checked in the browser like Signup), hint `Lost your phone, or an administrator account? Ask an administrator to reset your password (Django admin).`; on success `navigate('/login', { state: { message } })`; Login shows `location.state.message` above the form. "Forgot password?" becomes `<Link to="/forgot-password">`. Reuse `login-page` / `login-card` classes.

- [ ] **Step 1:** Make the changes.
- [ ] **Step 2: Run** `cd frontend && npm run lint && npm run build` — Expected: no lint errors, `built in`.
- [ ] **Step 3: Check in Docker** (`docker compose up --build -d`): create an account → QR page; confirm with a code computed by `docker compose exec backend python -c "import pyotp; print(pyotp.TOTP('<secret>').now())"` through the API (curl with CSRF) → 200; reset the password through the API → 200; sign in as `user1` → 409 with setup; sign in as `admin@tek-up.de` → 200. Record results.
- [ ] **Step 4: Commit** `feat(frontend): authenticator setup and forgot-password pages`.

### Task 6: Documentation

**Files:**
- Modify: `docs/PROJECT.md` (step 19; Auth API rows for the new/changed endpoints; demo users note: students set up the app at their next sign-in)
- Modify (outside the repo, not committed): `../UML-proj-ing4/final doc v2/cas-utilisation-fr.puml` (use cases « Créer un compte (avec application d'authentification) », « Réinitialiser le mot de passe (code de l'application) ») and `generer-rapport.py` (security table row, features section 5.1, API annex rows), then run it.

- [ ] **Step 1:** Edit the files.
- [ ] **Step 2: Run** `python generer-rapport.py` in `../UML-proj-ing4/final doc v2` — Expected: `Word :` and `PDF :` lines.
- [ ] **Step 3: Commit** `docs: authenticator app in PROJECT.md`.
