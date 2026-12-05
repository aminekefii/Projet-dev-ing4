# Authenticator app at sign-up and password reset — design

Date: 2026-12-05. Status: approved by the user (admins exempt).

## Intent

Students should be able to reset a forgotten password themselves (today the sign-in page has a
"Forgot password?" link that does nothing), and a new account should prove it belongs to a real
person holding a phone. The user chose an **authenticator app** (Google Authenticator, Microsoft
Authenticator…) over email codes: it works offline, needs no mail account, fits the "demo on my PC
only" decision, and is a recognised security feature (TOTP, RFC 6238).

## Decisions taken with the user

- The 6-digit code is asked **only at account creation and at password reset**. Signing in stays
  email + password.
- Built with **`pyotp` + `qrcode`** (approach A): Django creates the secret, draws the QR code as SVG
  and checks every code; React only displays the image and a code field.

## Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| A | `pyotp` + `qrcode` in Django | Two small libraries, all checks on the server, fits the React-calls-API pattern | **Chosen** |
| B | `django-otp` / `django-two-factor-auth` | Complete but built for 2FA at every sign-in with Django HTML pages; mostly unused here | Rejected |
| C | Django checks codes, React draws the QR (JS library) | Same result, job split across both sides, extra frontend dependency | Rejected |

Email codes (Mailpit or real SMTP) were discussed first and dropped in favour of the authenticator.

## Goals

1. **Sign-up**: after the form, the student scans a QR code and enters the current 6-digit code;
   only then is the account usable and signed in.
2. **Forgot password**: the student enters email + 6-digit code + new password (twice) and the
   password is changed, without any email.
3. Codes are checked by Django only; secrets never leave the server except inside the QR code /
   manual key shown once during setup.

## Non-goals

- 2FA at every sign-in.
- Email sending of any kind.
- Recovery codes, several devices per account, encrypting the secret in the database.
- Automatic clean-up of sign-ups that never finish setup (an admin can delete them).

## Anti-goals (would make it a failure even if it works)

- A student locked out with no way back: there must always be an admin path (Django admin).
- The reset page revealing whether an email has an account.
- A code that can be guessed by trying many times, or reused after being seen.

## Behaviour

### Data

New model `accounts.Authenticator` (one per user, `OneToOneField`, cascade on user delete):
- `secret`: base32 string from `pyotp.random_base32()` (32 chars).
- `confirmed_at`: `null` until the first correct code; set once.
- `last_used_step`: the 30-second time step of the last accepted code (a code is never accepted twice).
- `failed_attempts`, `locked_until`: rate limit (see below).
- Visible in the Django admin (secret read-only / hidden); deleting the row = "reset authenticator".

A user **has an authenticator** when the row exists with `confirmed_at` set.

### Sign-up

1. `/signup` form unchanged (first name, last name, email, password + confirmation).
2. `POST /api/auth/register/` creates the student (as today) and an unconfirmed `Authenticator`,
   **does not sign in**, stores the new user's id in the session (`pending_setup_user`), and returns
   `201 {setup: {email, qrSvg, secret}}`.
3. React goes to `/signup/authenticator`: steps ("Install Google Authenticator or Microsoft
   Authenticator, tap +, scan this code"), the QR code, the key in text (for manual entry), and a
   6-digit field.
4. `POST /api/auth/authenticator/confirm/ {code}`: checks the code for the pending user; on success
   sets `confirmed_at`, clears `pending_setup_user`, **signs in** and returns the user (200). Wrong
   code → 400 "That code is not correct. Check the app and try again." No pending user → 400
   "Your setup session has expired. Sign in to continue."
5. Closing the tab before step 4 is not a dead end: see "Sign-in" below.
6. Refreshing or opening `/signup/authenticator` directly: `GET /api/auth/authenticator/setup/` returns
   the pending setup `{email, qrSvg, secret}` from the session (404 when there is none, and React then
   sends the student to `/login`). *(Builder's call, settled in the design: the secret is shown again
   only while setup is pending and only to the same browser session.)*

### Sign-in

- Email + password as today.
- **Student without a confirmed authenticator** (new account that never finished, or a demo/old
  account): the correct password does not sign in; the response is `409 {setup: {email, qrSvg,
  secret}}` (a new unconfirmed authenticator is created if none exists, the existing unconfirmed
  secret is reused otherwise) and `pending_setup_user` is stored. React shows the same setup page;
  confirming signs in. So every student ends up with an authenticator, once.
- **Admins** (`User.role == 'admin'`: superuser or member of the admin group) are never asked: they
  sign in as today (user's decision). They recover through the Django admin or `createsuperuser`.
- Wrong password → 401 as today (no hint about setup state).

### Forgot password

- "Forgot password?" on `/login` goes to `/forgot-password`: email, 6-digit code, new password,
  confirmation, and the hint "Lost your phone, or an administrator account? Ask an administrator to
  reset your password (Django admin)."
- `POST /api/auth/password-reset/ {email, code, password}`:
  - success → new password set (Django validators, same rules as sign-up), 200; React goes to
    `/login` with "Password changed. Sign in with your new password." Not signed in automatically.
    Other open sessions of that user stop working (Django's session hash changes).
  - unknown email, suspended account, account without a confirmed authenticator, or wrong code →
    the **same** 400 "The email or code is not correct." (no account enumeration).
  - weak password → 400 with Django's message, code not consumed.

### Code checking rules (both flows)

- 6 digits, TOTP 30 s, accept the current step ±1 (clock drift), never a step ≤ `last_used_step`.
- After **5 wrong codes** for one account, codes for that account are refused for **15 minutes**
  (same generic message on the reset page; "Too many attempts. Try again in 15 minutes." on the
  setup page). A correct code resets the counter.
- Plus a per-IP limit with DRF throttling on the confirm and reset endpoints (10 requests per minute),
  so one machine cannot keep guessing across accounts. *(My call: someone who knows a student's email
  can still lock that student's reset for 15 minutes at a time; accepted for a local demo.)*
- QR content: `otpauth://totp/TEK-UP%20Certified%20Students:<email>?secret=<secret>&issuer=TEK-UP%20Certified%20Students`.
  SVG drawn with `qrcode`'s SVG factory (no Pillow).

### Admin path

- Student lost the phone: an admin deletes the student's Authenticator in the Django admin (and can
  set a new password there). At the next sign-in the student scans a new QR code.

## Constraints

- Same conventions as the rest of the project: DRF views in `accounts`, `{"detail": ...}` errors,
  CSRF on every POST, session auth, English UI text, tests with `manage.py test`.
- New dependencies: `pyotp`, `qrcode` (pinned in `requirements.txt`).
- Demo users (`user1`, `user2`) have no authenticator: at their next sign-in they get the setup
  page. The demo seed does not create authenticators.
- Docs: PROJECT.md step + API rows. The French report is outside the repo:
  `../UML-proj-ing4/final doc v2/generer-rapport.py` (python-docx script that builds
  `Rapport-final-TEK-UP-v2.docx/.pdf`); add the feature to its security and features sections and to
  `cas-utilisation-fr.puml` (sign-up with authenticator, forgot password), then re-run the script.

## Left to the builder

- Exact page layout and styling (reuse the existing `login-page` / `login-card` look).
- Field/model names beyond those above, migration details, module split.
- Whether the QR SVG is inlined or sent as a data URI.
