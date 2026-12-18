# TEK-UP Certified Students — v2

A simple overview of the project. We update this file after every step.

## The idea

TEK-UP Certified Students is a web portal where TEK-UP students prepare for IT certifications (Python Institute, Cisco, AWS, Microsoft, …).

- **Visitors** see the public site (home, news, contact form) and can create an account.
- **Students** sign in, browse the certification catalog, enrol in a course, watch the course videos, track their progress, practise with a "white test", and request an exam voucher when they are ready.
- **Admins** approve voucher requests, read contact messages, manage news images and see statistics.

v1 (`../Project`) was a PHP/MySQL demo. v2 rebuilds it with a modern stack: a React frontend and a Django backend, all running in Docker.

## Frameworks and tools

| Part | Technology | Why |
|---|---|---|
| Frontend | React 19 + Vite + TypeScript, React Router | Fast dev server, typed code, one page per v1 screen |
| Backend | Django 6 + Django REST Framework | Built-in auth, admin panel and ORM; DRF for the JSON API |
| Database | PostgreSQL 17 (Docker); SQLite for local dev without Docker | Real database in Docker, no setup locally |
| File storage | SeaweedFS (S3 API) in Docker; any hosted S3 in production | Uploads and course videos in object storage, like a real deployment |
| Runtime | Docker + docker compose, Nginx, gunicorn | Same setup on every machine |

## Project structure

```
Project_v2/
├── frontend/            React app (see frontend/README.md), Nginx config
│   └── src/api/         API layer: every call goes to Django
├── backend/             Django project
│   ├── config/          settings, URLs, S3 client, setup_storage command
│   ├── accounts/        users, sign up / in / out, student profile   (/api/auth/)
│   ├── courses/         catalog, enrolment, course player, import_course (/api/certifications/, /api/courses/)
│   ├── whitetest/       white test question banks and attempts       (/api/white-test/)
│   ├── vouchers/        exam voucher requests                        (/api/vouchers/)
│   ├── contact/         contact form and admin inbox                 (/api/messages/)
│   ├── news/            homepage news images                         (/api/news/)
│   ├── stats/           dashboards and statistics                    (/api/stats/)
│   ├── chatbot/         landing page assistant (Groq)                (/api/chatbot/)
│   ├── manage.py
│   └── requirements.txt
├── docs/                this file + design specs and plans (docs/superpowers/)
├── .env.example         Docker settings to copy to .env
└── docker-compose.yml   full app: Nginx + Django + PostgreSQL + SeaweedFS
```

## Steps done

1. **Frontend with React** (2026-09-26)
   All v1 pages ported to React: home, contact, sign in, student portal (dashboard, catalog, my certifications, course player, white test, final exams, profile) and admin pages (dashboard, vouchers, messages, news, statistics). Data comes from a mock API stored in the browser, so the app works without a backend.
2. **Docker for the frontend** (2026-10-17)
   `docker compose up --build -d` serves the production build with Nginx on http://localhost:8088. `docker compose --profile dev up dev` runs the dev server with hot reload.
3. **Sign in and sign up pages** (2026-10-17)
   New `/signup` page (first name, last name, email, password + confirmation) linked from the sign-in page. New accounts are students. For now it uses the mock API.
4. **Django backend created** (2026-10-17)
   Empty Django project in `backend/` (project package `config`). Nothing is connected to the frontend yet.
5. **Accounts app: sign up and sign in API** (2026-10-17)
   - Custom user model: people sign in with their **email** (no username), plus first name and last name. Passwords are hashed by Django.
   - Roles are Django groups `student` and `admin` (created by a migration). New sign-ups are students; superusers count as admins.
   - Sign-in uses Django session cookies, with CSRF protection on every POST.
   - Responses use the same user shape as the frontend: `id, email, firstname, lastname, role, createdAt`. Errors return `{"detail": "message"}`.
   - Automated tests: `python manage.py test accounts` (8 tests).
6. **Frontend sign in / sign up connected to Django** (2026-10-17)
   - The sign-in, sign-up and sign-out buttons now call the Django API. The Vite dev server forwards every `/api/...` request to Django on port 8000, so the browser sees one origin and the session cookie just works.
   - `frontend/src/api/http.ts` sends the CSRF token on every POST and turns Django's `{"detail": ...}` errors into the messages shown on the forms.
   - The other pages still use the mock data. After signing in, the Django user is linked to the mock user with the same email, so the demo data still shows up. New accounts start with no data.
   - Enrolment and voucher approval ask for the user's password again: the new `POST /api/auth/verify-password/` checks it in Django.
   - `python manage.py seed_demo_users` creates the demo accounts (user1, user2, admin @tek-up.de) in Django.

7. **Certifications and courses connected to Django** (courses app)
   - New `courses` app: certifications, course sections, videos, enrolments and watched videos, all visible in the Django admin.
   - `python manage.py seed_courses` creates the 40 certifications, the PCEP / PCAP courses and the demo enrolments (user1: 2 PCAP videos watched, user2: all of them).
   - Catalog, enrolment, "My certifications", cancel and the course player now call the Django API.
   - **Protected videos** (replaced by signed S3 links in step 16): video and subtitle files went through Django, which checks the enrolment. Files live in `backend/media/courses/<media path>/<section folder>/` (kept out of Git). Behind Nginx, set `COURSE_MEDIA_ACCEL = True` so Nginx sends the file (X-Accel-Redirect, location `/protected-media/` marked `internal`).
   - **Progress at 90 %**: the player sends the playback position and Django checks the 90 % rule itself, using the duration stored in the database. The position still comes from the browser, so a student who sends a fake position can cheat: it stops mistakes, not fraud.
   - **Open for enrolment** (difference with v1): v1 opened "the first 3 certifications in catalog order". v2 stores a `featured` checkbox per certification instead (PCEP, PCAP and AWS-CLF by default, the same 3), so an admin can open or close one in the Django admin. An unknown certification gets the same "not currently open" message as in v1.
   - The other pages (dashboard, vouchers, white test, profile) still read the mock data; enrolments are copied there from Django until they move too.
   - Automated tests: `python manage.py test courses` (12 tests).
8. **Contact messages connected to Django** (contact app, 2026-12-04)
   - New `contact` app (Django already has a built-in app called `messages`, so the name differs; the URLs are still `/api/messages/`). Model `ContactMessage`, same columns as v1's `contact_messages`, visible in the Django admin.
   - The contact form (Home and Contact pages) and the admin inbox (list, open, mark unread, delete) now call Django. Same rules as v1: a signed-in student's name and email come from their account, opening a message marks it read.
   - The public form is open to visitors but still checks the CSRF token (Django REST framework skips that check for visitors by default, so the app forces it).
   - The admin dashboard's "unread messages" number comes from Django; its other numbers still come from the mock until stats moves.
   - `python manage.py seed_messages` creates the demo message (Sarra Ben Ali).
   - Automated tests: `python manage.py test contact` (10 tests).
9. **News images connected to Django** (news app, 2026-12-04)
   - New `news` app, model `NewsImage` (file, size, upload date), visible in the Django admin. The homepage carousel and the admin News page now call Django.
   - Same rules as v1: JPG / PNG / WEBP / GIF up to **5 MB** (the mock allowed only 1 MB because of browser storage), the format is read from the file's content, not its name, and files are renamed `news_<time>_<random>.<ext>`. Deleting an image also deletes the file.
   - The 8 demo photos moved from `frontend/public/assets/images/news/` to `backend/news/seed_images/`; `python manage.py seed_news` uploads them into the storage (running it twice adds nothing).
   - Automated tests: `python manage.py test news` (10 tests).

10. **Whole app in Docker** (2026-12-04)
    - `docker compose up --build -d` runs three containers: **web** (Nginx: React build, single entry point on :8088), **backend** (Django with gunicorn, not reachable from outside) and **db** (PostgreSQL 17, data in the `pgdata` volume).
    - Nginx forwards `/api/` and `/django-admin/` to Django, serves the admin's CSS from `/static/` and news images from `/media/` (shared volumes), and sends course videos through the internal `/protected-media/` location once Django has checked the enrolment (X-Accel-Redirect, so seeking works). Images and videos moved to S3 storage in step 16.
    - The Django admin moved from `/admin/` to `/django-admin/` (local dev too): `/admin/...` are the React admin pages.
    - Settings come from environment variables (`.env`, see `.env.example`); with no `.env`, local dev is unchanged (SQLite, DEBUG on). With `DJANGO_DEBUG=false`, Django refuses to start without `DJANGO_SECRET_KEY`.
    - On every start the backend waits for PostgreSQL, applies migrations, collects static files and, when `DJANGO_SEED_DEMO=true`, runs the seed commands (they never create duplicates).
    - Tests also pass on PostgreSQL: `docker compose run --rm -e DJANGO_SEED_DEMO=false backend python manage.py test`.

11. **Student profile connected to Django** (accounts app, 2026-12-04)
    - New `Profile` model (phone, address, photo), one per student, created the first time the page opens. Name, email and student ID stay read-only, as in v1.
    - Photo: JPG / PNG / WEBP up to **5 MB** (the mock allowed 1 MB), format read from the file's content, saved through the storage layer as `avatars/user_<id>_<time>_<random>.<ext>` (the random part stops people guessing another student's photo URL); the previous photo is deleted.
    - "Certifications earned" now counts the real earned enrolments (v1 always showed 0).
    - The "real format" check is shared by news and profile photos (`backend/config/uploads.py`).
    - Automated tests: `python manage.py test accounts` (9 profile tests).

12. **White test connected to Django** (whitetest app, 2026-12-05)
    - New `whitetest` app: question bank (`Question`, per certification, editable in the Django admin) and saved attempts (`Attempt` with its 5 drawn `AttemptItem`s). `python manage.py seed_questions` loads the 20 PCAP questions (running it twice adds nothing).
    - **Random draw** (difference with v1, which asked every question in a fixed order): each test draws 5 random questions from the bank, in random order; the choices keep their order.
    - **Timer on the server**: 10 minutes counted from the start, checked by Django on every request. A timed-out test is submitted with its unanswered questions wrong; a timed-out answer is not stored.
    - **Resume**: leaving the page does not lose the test. The intro page shows "Resume (m:ss left)" and "Start over" while a test is open; "Start the test" otherwise. Starting again abandons the open test and draws a new one.
    - The rules are the same as v1: the white test unlocks at 100 % progress, pass mark 70 %, a certification with no questions shows "No white test available yet." The result page shows the latest finished test.
    - The mock white test code (question bank, saved state) was removed from the frontend; the mock database version went to 2 so old saved data resets.
    - Automated tests: `python manage.py test whitetest`.

13. **Vouchers connected to Django** (vouchers app, 2026-12-05)
    - New `vouchers` app: `VoucherRequest` (one per student and certification: pending, approved, rejected or earned). The Final Exams page and the admin Voucher requests page now call Django.
    - **New rule** (difference with v1): a voucher can only be requested after passing the white test (70 % or more on any attempt). The Final Exams page shows "Pass the white test first" (link to the test) or "White test not available yet" until then.
    - A student cannot cancel an enrolment that has a pending or approved voucher request (400 with a message on My Certifications).
    - Admin: approve needs the admin's password, checked by Django in the same request (400 when wrong). New "Mark as earned" on approved requests: the enrolment becomes earned and shows on My Certifications and the profile. Earned requests have no more buttons. The voucher email is still built in the browser after an approval.
    - The mock voucher functions were removed from the frontend; the mock `voucherRequests` table stays because the statistics still read it.
    - Automated tests: `python manage.py test vouchers`.

14. **Dashboards and statistics connected to Django** (stats app, 2026-12-05)
    - New read-only `stats` app with one endpoint per page: student dashboard, admin dashboard, admin statistics. The numbers are counted by the database.
    - **Ready for the exam** now means progress 100 % **and** white test passed (the moment a voucher can be requested); an earned certification no longer counts as ready.
    - **Students** counts only students (v1 counted every user, admins included).
    - Before counting, white tests whose 10 minutes ran out are closed, so a passing test that was never submitted still counts.
    - Automated tests: `python manage.py test stats`.

15. **Frontend mock deleted** (2026-12-05)
    - Every page now reads Django, so the browser mock (`db.ts`, `fixtures.ts`, `queries.ts`, `util.ts`), the copies of Django data into it and the "Reset demo data" link were removed (about 500 lines).

16. **S3 storage for images and course videos** (2026-12-05)
    - New `storage` container: **SeaweedFS** with the S3 API on port 8333 (this PC only). Two buckets: `tekup-media` (public read, no listing: news images, profile photos) and `tekup-courses` (private: course videos and subtitles). `setup_storage` creates them when the backend starts.
    - **Videos through signed links**: the stream URL checks the enrolment, then redirects to a link signed for 2 hours (`COURSE_LINK_SECONDS`); the browser streams straight from the storage and seeking works. Subtitles are read from the bucket and returned by Django.
    - Nothing is served from local folders any more: the `media` volume, Nginx `/media/` and `/protected-media/`, X-Accel-Redirect and `backend/media/` are gone.
    - **Real PCEP course**: `import_course` uploads a course folder (v1 layout `1. Section/1. Title.mp4` + `.srt`), converts subtitles to WebVTT and syncs the sections and videos. Running it again uploads nothing new and keeps students' progress. PCEP: 5 sections, 115 videos.
    - Safety: with `DJANGO_DEBUG=false`, Django refuses to start with missing or public S3 keys.
    - Explained in detail in `../UML-proj-ing4/s3-storage-explained.md`.
    - Automated tests: `python manage.py test config courses` (storage, signed links, import).

17. **Review fixes** (2026-12-05)
    - Import: refuses two folders or videos that would get the same storage name, re-uploads subtitles whose text changed, deletes the files of videos removed from the course, reads old Windows (cp1252) subtitles.
    - `setup_storage` creates a bucket only when it is missing; a refused access (wrong keys) stops the start instead of being hidden.
    - Docker: storage and backend have healthchecks, so Django waits for the storage and Nginx waits for Django (no more 502 for a few seconds after a start). `S3_PUBLIC_URL` follows `S3_PORT` unless set. `/django-admin` without the slash works.
    - Profile: a field not sent keeps its value, a non-text value is refused, the photo file is removed if saving fails, and the Django admin can no longer upload a photo (read-only there).
    - An upload over Nginx's 20 MB limit shows "The file is too large (max 5 MB)." instead of "Request failed (413)."
    - Statistics bars round halves up (12.5 % → 13 %), like v1.

18. **PCEP white test, only Python courses open** (2026-12-05)
    - `seed_questions` now also loads 20 PCEP questions (literals, operators, types, loops, lists, functions, exceptions); the test works like PCAP's: 5 random questions, 10 minutes, 70 % to pass.
    - Only **PCEP and PCAP** are open for enrolment; every other certification shows **Locked** in the catalog (AWS Cloud Practitioner was open before; a migration closed it once).
    - The demo seeding no longer resets "open for enrolment" on every start: what an admin ticks in the Django admin stays.
19. **Authenticator app at sign-up and password reset** (2026-12-05)
    - A new account ends on a QR code page (`/signup/authenticator`): the student scans it with Google or Microsoft Authenticator and types the 6-digit code; only then is the account signed in.
    - Students who have no authenticator yet (the demo users, older accounts) get the same page once, at their next sign-in. Admins never do.
    - "Forgot password?" works (`/forgot-password`): email + code from the app + new password. Other open sessions of that student are signed out.
    - Codes: `pyotp` (TOTP, 30 s), QR code drawn by `qrcode` as SVG. A code works once; 5 wrong codes lock the account's codes for 15 minutes; at most 10 tries a minute per address.
    - An unfinished setup (QR code page left open) expires after 15 minutes and ends when someone else signs in on that browser. The per-address limit is counted in a database cache shared by the 3 gunicorn workers (`createcachetable` runs at start).
    - Lost phone: an admin deletes the student's row in Django admin → *Authenticators* (the student scans a new QR code at the next sign-in) and can set a new password on the user.

20. **Chatbot on the landing page** (2026-12-18)
    - A round icon at the bottom right of the home page opens a small chat that answers questions about the platform, in the visitor's language.
    - The browser calls Django (`POST /api/chatbot/`, new `chatbot` app) and Django calls **Groq** (model `openai/gpt-oss-120b`, `GROQ_MODEL` can name another one that accepts `reasoning_effort`), so the key never reaches the browser.
    - Demo: what it knows is a fixed text in `backend/chatbot/knowledge.py`, to update by hand. Conversations are not stored by the app; questions are sent to Groq.
    - Set `GROQ_API_KEY` in `.env` (key from https://console.groq.com/keys), then `docker compose up -d`. Local dev without Docker: set it as an environment variable before `runserver`. Without a key, without internet or over the quota, the chat says it is not available and links to the contact page.
    - Limits: 500 characters per question, 5 questions a minute per address; Groq has its own daily limit for the whole project.
    - Automated tests: `python manage.py test chatbot` (Groq is replaced by a fake).

### File storage

Every uploaded file lives in S3 object storage, through Django's storage layer (`django-storages` + `boto3`):

| What | Bucket | Who can read it |
|---|---|---|
| News images, profile photos | `tekup-media` | anyone with the file's address (no listing) |
| Course videos, subtitles | `tekup-courses` | nobody directly: enrolled students get a 2-hour signed link from Django |

| Where | Storage |
|---|---|
| Docker | the `storage` container (SeaweedFS), data in the `seaweed` volume |
| Local dev without Docker | the same container: `docker compose up -d storage` |
| Real deployment | a hosted S3 service (AWS S3, Cloudflare R2, …): only `.env` changes |

MinIO was considered but its free edition is no longer maintained (GitHub repository archived in April 2026, official Docker image removed), so SeaweedFS was chosen instead.

## Auth API

| Method | URL | What it does |
|---|---|---|
| GET | `/api/auth/csrf/` | Sets the `csrftoken` cookie. Call it once before any POST |
| POST | `/api/auth/register/` | Body `firstname, lastname, email, password`. Creates a student, not signed in yet: 201 `{setup: {email, qrSvg, secret}}`. Email taken → 409 |
| GET | `/api/auth/authenticator/setup/` | The setup still pending in this browser (200 `{setup}`), else 404 |
| POST | `/api/auth/authenticator/confirm/` | Body `code`. Right code → signs in, returns the user (200). Wrong code, locked or no pending setup → 400. 10 tries/min |
| POST | `/api/auth/login/` | Body `email, password`. Signs in (200). Wrong details → 401. Student without an authenticator → 409 `{detail, setup}` |
| POST | `/api/auth/password-reset/` | Body `email, code, password`. New password (200 `{message}`), not signed in. Weak password → 400 with the rule; any other failure → 400 "The email or code is not correct." 10 tries/min |
| POST | `/api/auth/logout/` | Signs out (204) |
| GET | `/api/auth/me/` | The signed-in user (200), or 403 when nobody is signed in |
| POST | `/api/auth/verify-password/` | Body `password`. 204 if it is the signed-in user's password, 400 if not |

Every POST must send the header `X-CSRFToken: <value of the csrftoken cookie>`.
Passwords follow Django's rules: at least 8 characters, not too common, not all numbers, not too close to the name or email.


## Courses API (students only)

| Method | URL | What it does |
|---|---|---|
| GET | `/api/certifications/catalog/` | Certifications grouped by category, with `enrolled` and `featured` |
| POST | `/api/certifications/<id>/enroll/` | Body `password`. Enrols (201), already enrolled → `info` (200), closed / wrong password → 400 |
| GET | `/api/certifications/mine/?filter=all\|earned\|in_progress` | The student's enrolments and counters |
| POST | `/api/certifications/<id>/cancel/` | Cancels an in-progress enrolment (200), else 400 |
| GET | `/api/courses/<id>/` | Sections, videos, progress. Unknown → 404, not enrolled → 403 |
| POST | `/api/courses/videos/<id>/watched/` | Body `position, duration` (seconds). Counts the video once past 90 %, returns the new progress |
| GET | `/api/courses/videos/<id>/stream/` | Enrolled students: 302 to a signed storage link valid 2 hours. Not enrolled → 403, no file → 404 |
| GET | `/api/courses/videos/<id>/subtitles/` | Enrolled students: the .vtt subtitles (`text/vtt`), read from the bucket |

## Messages API

| Method | URL | Who | What it does |
|---|---|---|---|
| POST | `/api/messages/` | anyone | Body `name, surname, email, message`. Saves the message (201). Empty field or bad email → 400 |
| GET | `/api/messages/?filter=all\|unread\|read` | admin | `{rows, counts}`, newest first |
| GET | `/api/messages/<id>/` | admin | The message, now marked read. Unknown → 404 |
| POST | `/api/messages/<id>/mark-unread/` | admin | Marks it unread (204) |
| POST | `/api/messages/<id>/delete/` | admin | Deletes it (204) |

## News API

| Method | URL | Who | What it does |
|---|---|---|---|
| GET | `/api/news/` | anyone | `[{id, name, url, sizeBytes, uploadedAt}]`, newest first |
| POST | `/api/news/` | admin | Multipart form, field `image`. Saves it (201). Too large / wrong format / no file → 400 |
| POST | `/api/news/<id>/delete/` | admin | Deletes the image and its file (200). Unknown → 404 |

## Profile API (students only)

| Method | URL | What it does |
|---|---|---|
| GET | `/api/auth/profile/` | `{user, studentId, phone, address, photo (URL or null), earnedCount, memberSince}` |
| POST | `/api/auth/profile/` | JSON `{phone, address}`, trimmed (empty clears). Too long (50 / 255 characters) or not a JSON object → 400 |
| POST | `/api/auth/profile/photo/` | Multipart form, field `photo`. Replaces the photo (200). Too large / wrong format / no file → 400 |

## White test API (students only)

All URLs start with `/api/white-test/<certId>/`. Not enrolled or progress below 100 % → 403, unknown certification → 404.

| Method | URL | What it does |
|---|---|---|
| GET | `/api/white-test/<id>/` | `{certification, questionCount, available, inProgress}`; `inProgress` is `null` or `{remainingSeconds}` |
| POST | `/api/white-test/<id>/start/` | Draws 5 questions and starts the timer (`{}`). No questions for this certification → 400 |
| GET | `/api/white-test/<id>/current/` | `{status: 'none'}`, `{status: 'submitted'}`, or `{status: 'question', index, total, question, choices, selected, remainingSeconds}` |
| POST | `/api/white-test/<id>/answer/` | Body `{choice}` (A to D). Returns `{status: 'next'}` or `{status: 'submitted'}`. No choice → 400, no test → 404 |
| GET | `/api/white-test/<id>/result/` | `{certification, correct, total, pct, passed, items}` for the latest finished test. None yet → 404 |

## Vouchers API

| Method | URL | What it does |
|---|---|---|
| GET | `/api/vouchers/` | Students: courses at 100 %, `[{certification, progress, voucher, whiteTest}]`; `voucher` is `pending`, `approved`, `rejected`, `earned` or `null`; `whiteTest` is `passed`, `not_passed` or `unavailable` |
| POST | `/api/vouchers/<certId>/request/` | Students: asks for a voucher (`{}`). Not enrolled, below 100 % or white test not passed → 403, unknown certification → 404. A rejected request becomes pending again |
| GET | `/api/vouchers/admin/?filter=` | Admins: `{rows, counts}`; filter `all`, `pending`, `approved`, `rejected` or `earned` |
| POST | `/api/vouchers/admin/<id>/` | Admins: body `{action, password?}`, action `approve` (needs the admin password, wrong → 400), `reject`, `reset` or `earn` (approved only). Returns `{}`; unknown request → 404 |

`POST /api/certifications/<id>/cancel/` now answers 400 when a pending or approved voucher request exists.

## Stats API

| Method | URL | Who | What it does |
|---|---|---|---|
| GET | `/api/stats/dashboard/` | student | `{displayName, email, earned, inProgress, examReady}` |
| GET | `/api/stats/admin-dashboard/` | admin | `{pendingVouchers, students, enrolments, unreadMessages}` |
| GET | `/api/stats/admin/` | admin | `{students, catalogSize, enrolments, inProgress, earned, examReady, vouchers, pendingVouchers, top}`; `top` = 5 certifications with the most enrolments |

## How to run

**Frontend**

```
cd frontend
npm install
npm run dev          # http://localhost:5173 (start the backend first: /api goes to Django)
```

**Backend**

```
cd backend
py -3.13 -m venv .venv                 # first time only
.venv\Scripts\activate
pip install -r requirements.txt        # first time only
docker compose up -d storage           # from the project folder: Django needs the S3 storage
python manage.py migrate               # create / update the database
python manage.py createcachetable      # cache used by the per-address limits (codes, chatbot)
python manage.py setup_storage         # create the buckets
python manage.py seed_demo_users       # first time: demo accounts from frontend/README.md
python manage.py seed_courses          # then: certifications, courses, demo enrolments
python manage.py seed_messages         # demo contact message
python manage.py seed_news             # demo news photos
python manage.py seed_questions        # PCAP and PCEP white test questions
python manage.py createsuperuser       # optional: your own admin account
python manage.py runserver             # http://127.0.0.1:8000  (admin panel: /django-admin/)
python manage.py test                  # run the tests
```

**Docker (whole app)**

```
copy .env.example .env                 # first time: then change DJANGO_SECRET_KEY, POSTGRES_PASSWORD and the S3 keys
docker compose up --build -d           # http://localhost:8088  (Django admin: /django-admin/)
docker compose logs -f backend         # see migrations, seeding, requests
docker compose down                    # stop (add -v to also delete the database and the stored files)
```

**Import a course's videos** (folder layout `1. Section/1. Title.mp4` + `.srt`; safe to repeat):

```
docker compose run --rm --no-deps --entrypoint python -v "<course folder>:/import:ro" backend manage.py import_course /import PCEP
```

In Git Bash on Windows, put `MSYS_NO_PATHCONV=1` in front and write the folder as `C:/...`.

| Variable | Used for |
|---|---|
| `DJANGO_SECRET_KEY` | required when `DJANGO_DEBUG=false` |
| `DJANGO_DEBUG` | `false` under Docker (default `true` locally) |
| `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` | comma-separated; the address people open (`localhost:8088`) |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | database created by the `db` container (`POSTGRES_HOST` is set by compose) |
| `DJANGO_SEED_DEMO` | `true`: create the demo accounts and data on start |
| `WEB_PORT` | host port of the app (default 8088) |
| `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | storage keys; private values required when `DJANGO_DEBUG=false` |
| `S3_PORT` | host port of the storage, this PC only (default 8333) |
| `S3_PUBLIC_URL` | address the browser uses for images and signed video links (default `http://localhost:<S3_PORT>`; `https://...` on a real server) |
| `S3_MEDIA_BUCKET`, `S3_COURSES_BUCKET`, `S3_REGION` | bucket names (`tekup-media`, `tekup-courses`) and signing region |
| `COURSE_LINK_SECONDS` | life of a signed video link (default 7200 = 2 hours) |

## Next steps

- Open more certifications when their videos and white-test questions are ready (videos: `import_course`, questions and opening: Django admin).
- Report and presentation.
