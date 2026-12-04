# Docker stack (Nginx + Django + PostgreSQL) — design

Date: 2026-12-04 · Status: approved

## Why

Step 1 of 3 (Docker → backend gaps vs the PHP project → S3 storage). `docker compose up` must run the whole app
(frontend, API, database) the way it would run on a server, so the graded project can be validated in one command.
Today the compose file only builds the frontend, so the Docker build at :8088 cannot sign in (nothing behind `/api`).

## Goals

- One command, `docker compose up --build`, gives a working app on http://localhost:8088: sign in, courses, news
  (list, admin upload/delete), contact form and admin inbox.
- PostgreSQL in Docker; settings from environment variables (`.env`, with `.env.example` committed, no secrets in Git).
- Protected course videos served by Nginx after Django's enrolment check (`COURSE_MEDIA_ACCEL=True`).
- The local workflow is unchanged: `python manage.py runserver` + Vite with SQLite, no `.env` needed.

## Non-goals

- SeaweedFS / S3 (step 3). Mailpit (nothing sends email yet). HTTPS, CI, a production host.

## Approaches

1. **Nginx in the existing `web` image is the single entry point (chosen)**: it serves the React build and forwards
   `/api/`, `/admin/` to gunicorn; matches `architecture-notes.txt` and the existing X-Accel-Redirect code.
2. A separate Nginx container in front of a frontend container: one more service, no gain.
3. Django serves everything (WhiteNoise, FileResponse for videos): loses Nginx range/seek handling and X-Accel.

## Design

- **`backend` service** — `backend/Dockerfile`, `python:3.13-slim`, `pip install -r requirements.txt` (+ `gunicorn`,
  `psycopg[binary]`). Entrypoint: wait for the database, `migrate`, `collectstatic`, then gunicorn on :8000.
  Not published to the host; only Nginx talks to it.
- **`db` service** — `postgres:17-alpine`, named volume `pgdata`, healthcheck; backend starts when it is healthy.
- **Settings** (`config/settings.py`) read the environment, with dev defaults:
  `DJANGO_SECRET_KEY` (insecure default only when DEBUG), `DJANGO_DEBUG` (default true), `DJANGO_ALLOWED_HOSTS`,
  `DJANGO_CSRF_TRUSTED_ORIGINS`, `POSTGRES_DB/USER/PASSWORD/HOST/PORT` (PostgreSQL when `POSTGRES_HOST` is set,
  SQLite otherwise), `COURSE_MEDIA_ACCEL`. `STATIC_ROOT` for collectstatic.
- **Volumes**: `static` (backend writes, Nginx reads `/static/`), `media` (news uploads; backend writes, Nginx reads
  `/media/`), host folder `backend/media/courses` mounted read-only into Nginx for `/protected-media/` (internal).
- **`web` service / `frontend/nginx.conf`**: `/api/` and `/admin/` → `http://backend:8000` (Host header kept so
  Django's CSRF origin check passes); `/static/` and `/media/` from the volumes; `/protected-media/` `internal`;
  `client_max_body_size` above the 5 MB upload limit; SPA fallback unchanged. The old `frontend/public/media` mount
  goes away (videos now come through Django).
- **`dev` profile** unchanged (Vite on :5173, Django on the host).
- Docs: `docs/PROJECT.md` (how to run with Docker, environment variables).

## Checks

`docker compose up --build`; on :8088 sign in as admin, open courses, news list, upload and delete an image, send a
contact message and read it in the inbox; `/media/courses/...` and `/protected-media/...` give 404 from outside;
`python manage.py test` inside the backend container against PostgreSQL.

## Left to the builder

Exact gunicorn worker count, the database-wait mechanism, file layout of the entrypoint script.
