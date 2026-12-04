# Messages (contact form + admin inbox) on Django — design

Date: 2026-12-04 · Status: approved

## Why

Move the contact-form messages from the browser mock (`frontend/src/api/messages.ts`) to Django, one feature at a
time, so v2 runs on a real backend. Behaviour follows v1 (`../Project/contact.php`, `admin-messages.php`,
`admin-message.php`); the frontend pages stay unchanged.

## Goals

- Public contact form (Home + Contact pages) saves messages in Django, for visitors and signed-in users.
- Signed-in student: name, surname and email come from the account; posted values are ignored (v1).
- Validation (v1 order and messages): any empty field → "Please fill in all fields."; bad email →
  "Please enter a valid email address.". Name/surname cut to 100 chars, email to 255.
- Admin inbox: newest first, filter `all | unread | read`, counts for each.
- Opening a message marks it read; admin can mark unread or delete.
- Admin dashboard's "unread messages" count comes from Django.

## Non-goals

- Replying by email from the app (v1 used a `mailto:` link; unchanged).
- Moving the rest of `stats.ts` (done later, when every feature is on Django).
- Pagination, search, spam protection.

## Approaches

1. **Plain DRF `APIView`s in a new `messages` app, POST for actions (chosen).** Same style as `accounts` and `courses`;
   keeps the response shapes the frontend already uses; `http.ts` already supports GET/POST.
2. DRF `ModelViewSet` + router: less code, but changes URLs/shapes and needs `DELETE` in `http.ts`.
3. Real `DELETE` verbs on the plain views: more REST-like, but extends `http.ts` for no user-visible gain.

## Design

- App `contact` (see builder notes), model `ContactMessage`: `name` (100), `surname` (100), `email` (255), `message` (text),
  `status` (`unread`/`read`, default `unread`), `submitted_at` (auto). Registered in the Django admin.
- Endpoints (errors as `{"detail": "..."}`):

| Method | URL | Who | Result |
|---|---|---|---|
| POST | `/api/messages/` | anyone (CSRF required) | 201 |
| GET | `/api/messages/?filter=all\|unread\|read` | admin | `{rows, counts: {all, unread, read}}` |
| GET | `/api/messages/<id>/` | admin | message, marked read; 404 if missing |
| POST | `/api/messages/<id>/mark-unread/` | admin | 204 |
| POST | `/api/messages/<id>/delete/` | admin | 204 |

- Message JSON = frontend `ContactMessage` type: `id, name, surname, email, message, status, submittedAt`.
- `seed_messages` management command: the demo message from Sarra Ben Ali (as in `fixtures.ts`).
- Frontend: `api/messages.ts` calls the endpoints; `stats.adminDashboard()` takes `unreadMessages` from
  `GET /api/messages/?filter=unread` counts.

## Builder notes (my calls)

- Django already ships `django.contrib.messages` (app label `messages`), so the new app is called `contact` with
  model `ContactMessage`; URLs stay `/api/messages/`.
- Non-admin on admin endpoints → 403 "You do not have access to this page." (same wording as `courses.IsStudent`).
- Unknown id on mark-unread/delete: 204 (v1 silently did nothing).
