# TEK-UP Certified Students — v2 frontend

React + Vite + TypeScript port of the v1 PHP pages (`../../Project`). Every page calls the Django backend (`../backend`) through `src/api/`.

## Run

    npm install
    npm run dev      # http://localhost:5173 — /api is proxied to Django on :8000 (start it first)
    npm run build    # type-check + production build
    npm run lint

## Run with Docker

From `Project_v2/`:

    docker compose up --build -d             # whole app behind Nginx: http://localhost:8088
    docker compose --profile dev up dev      # Vite dev server with hot reload: http://localhost:5173
    docker compose down

Ports can be changed with `WEB_PORT` / `DEV_PORT` (e.g. `WEB_PORT=9000 docker compose up -d`).

## Demo accounts

Created by `python manage.py seed_demo_users` (in `../backend`; automatic under Docker).

| Role | Email | Password |
|---|---|---|
| Student (PCAP at 33 %) | user1@tek-up.de | 123456789 |
| Student (PCAP complete) | user2@tek-up.de | 123456789 |
| Admin | admin@tek-up.de | admin123 |

## API layer

- `src/api/*.ts` — one module per domain; every function is async and calls `/api/...` on Django.
- `src/api/http.ts` — `fetch` wrapper: sends the CSRF token, turns `{detail}` errors into `ApiError`.
- `src/api/types.ts` — the shapes Django returns.

## Images and course videos

News images and profile photos come from the S3 storage (`http://localhost:8333/tekup-media/...`).
Course videos are private: the player asks Django, which checks the enrolment and redirects to a 2-hour signed link.
Videos are added with the `import_course` command (see `../docs/PROJECT.md`).

## Differences from v1

See "Known v1 bugs: decisions" in `../docs/superpowers/plans/2026-09-26-frontend-migration.md` and the steps in `../docs/PROJECT.md`.
