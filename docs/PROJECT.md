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
| Database | SQLite for now → PostgreSQL later | SQLite needs no setup while we start |
| Runtime | Docker + docker compose, Nginx | Same setup on every machine |

## Project structure

```
Project_v2/
├── frontend/            React app (see frontend/README.md)
│   └── src/api/         API layer: auth calls Django, the rest is still a mock (data saved in the browser)
├── backend/             Django project
│   ├── config/          settings, URLs, WSGI/ASGI
│   ├── accounts/        users, sign up, sign in, sign out (API under /api/auth/)
│   ├── manage.py
│   └── requirements.txt
├── docs/                this file + design specs and plans
└── docker-compose.yml   runs the frontend (backend to be added)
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
   - **Protected videos**: video and subtitle files go through Django, which checks the enrolment. Files live in `backend/media/courses/<media path>/<section folder>/` (kept out of Git). Behind Nginx, set `COURSE_MEDIA_ACCEL = True` so Nginx sends the file (X-Accel-Redirect, location `/protected-media/` marked `internal`).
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

### File storage

Uploaded files go through Django's storage layer, so the code is the same wherever the files live:

| Where | Storage |
|---|---|
| Development | local folder `backend/media/public/` (kept out of Git), served by Django at `/media/` (the Vite dev server forwards `/media` too) |
| Docker (project validation, next step) | SeaweedFS, an S3-compatible storage container |
| Real deployment | a hosted S3 service (AWS S3, Cloudflare R2, …): only the settings change |

Course videos stay in `backend/media/courses/`, **outside** `MEDIA_ROOT`, so they are never public: Django checks the enrolment first.
MinIO was considered but its free edition is no longer maintained (GitHub repository archived in April 2026, official Docker image removed), so SeaweedFS was chosen instead.

## Auth API

| Method | URL | What it does |
|---|---|---|
| GET | `/api/auth/csrf/` | Sets the `csrftoken` cookie. Call it once before any POST |
| POST | `/api/auth/register/` | Body `firstname, lastname, email, password`. Creates a student and signs in (201). Email taken → 409 |
| POST | `/api/auth/login/` | Body `email, password`. Signs in (200). Wrong details → 401 |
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
| GET | `/api/courses/videos/<id>/stream/` | The video file, enrolled students only |
| GET | `/api/courses/videos/<id>/subtitles/` | The .vtt subtitles, enrolled students only |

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
python manage.py migrate               # create / update the database
python manage.py seed_demo_users       # first time: demo accounts from frontend/README.md
python manage.py seed_courses          # then: certifications, courses, demo enrolments
python manage.py seed_messages         # demo contact message
python manage.py seed_news             # demo news photos
python manage.py createsuperuser       # optional: your own admin account
python manage.py runserver             # http://127.0.0.1:8000  (admin panel: /admin/)
python manage.py test                  # run the tests
```

## Next steps

- Move the other features from the mock API to Django, one by one. Still on the mock: profile, white test and vouchers (teammate branch `feature/t3-exams-vouchers`), stats (last, once everything else is on Django).
- Switch to PostgreSQL and add the backend, Nginx and SeaweedFS (S3 storage for news images and course videos) to `docker-compose.yml` (until then, the Docker production build at :8088 can't sign in: it has no backend behind `/api`).
