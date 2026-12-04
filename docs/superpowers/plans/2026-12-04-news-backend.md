# News on Django — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** News images are uploaded, listed and deleted through Django, stored via Django's storage layer.

**Architecture:** New app `news` (model `NewsImage` with a `FileField`, DRF `APIView`s, URLs `/api/news/`), same style
as `contact`. Files go to `default_storage` (local `media/public/` now, S3 later). Frontend `news.ts` switches to Django.

**Tech Stack:** Django 6, DRF 3.18, React 19 + TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-04-news-backend-design.md`

## Global Constraints

- Messages verbatim: "The file is too large (max 5 MB).", "Unsupported format. Use JPG, PNG, WEBP or GIF.", "Image uploaded — it's now live on the homepage.", "Image removed.", "File not found.", "Please choose an image to upload.", "You do not have access to this page."
- Max size `5 * 1024 * 1024` bytes (exactly 5 MB allowed, one byte more refused).
- Stored name pattern `news_<unix seconds>_<8 lowercase hex>.<jpg|png|webp|gif>`, under `news/` in the storage.
- Never touch storage by path: only `default_storage` / FieldFile APIs (`save`, `delete`, `url`), so S3 works later.
- CSRF on every POST (admins are signed in, so DRF's `SessionAuthentication` already enforces it).

## Review Focus

- File with an image extension but other content (e.g. `evil.png` containing text) → "Unsupported format…". Test in Task 1.
- Course videos must not be reachable via `/media/courses/...` → 404. Test in Task 1.
- Size exactly 5 MB accepted, 5 MB + 1 refused. Test in Task 1.
- Delete when the stored file is already missing → row still removed, 200 "Image removed." (no 500). Test in Task 1.
- Running `seed_news` twice → no duplicates. Test in Task 1.

---

### Task 1: Backend `news` app

**Files:**
- Create: `backend/news/{__init__,apps,models,admin,views,urls,tests}.py`, `backend/news/migrations/0001_initial.py` (makemigrations), `backend/news/management/commands/seed_news.py` (+ `__init__.py`s)
- Move: `frontend/public/assets/images/news/*.jpg` → `backend/news/seed_images/` (`git mv`)
- Modify: `backend/config/settings.py` (`'news'` in `INSTALLED_APPS`; `MEDIA_ROOT = BASE_DIR / 'media' / 'public'`; `MEDIA_URL = '/media/'`), `backend/config/urls.py` (`path('api/news/', include('news.urls'))`; `+ static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)` — only active in DEBUG)

**Interfaces:**
- Produces (HTTP): `GET /api/news/` → `[{id, name, url, sizeBytes, uploadedAt}]` newest first; `POST /api/news/` multipart `image` → 201 `{message}` / 400 `{detail}`; `POST /api/news/<id>/delete/` → 200 `{message}` / 404 `{detail}`.

- [ ] **Step 1: Write failing tests** `backend/news/tests.py`, class `NewsTests(APITestCase)`; every test runs with `@override_settings(MEDIA_ROOT=<tempdir>)` (class-level, temp dir removed in `tearDownClass`). Helpers like `contact/tests.py` plus `png(size=None)` returning `SimpleUploadedFile('photo.png', PNG_MAGIC + padding, 'image/png')`. Tests:
  - `test_admin_uploads_image`: 201, message exact; one row; `name` matches `^news_\d+_[0-9a-f]{8}\.png$`; `default_storage.exists('news/'+name)`; `size_bytes` == upload size.
  - `test_types_detected_from_content`: JPEG/GIF/WEBP magic → 201 with `.jpg/.gif/.webp`; `evil.png` with `b'hello'` → 400 "Unsupported format. Use JPG, PNG, WEBP or GIF."
  - `test_size_limit`: exactly 5 MB → 201; 5 MB + 1 → 400 "The file is too large (max 5 MB)."
  - `test_no_file`: POST with no `image` → 400 "Please choose an image to upload."
  - `test_public_list_newest_first`: two images (older `uploaded_at` updated to −1 day) → visitor GET 200, ids newest first, keys `{'id','name','url','sizeBytes','uploadedAt'}`, `url` starts with `/media/news/`.
  - `test_delete_removes_file`: 200 "Image removed."; row gone; file gone from storage; unknown id → 404 "File not found.".
  - `test_delete_with_missing_file`: delete the file from storage first, then endpoint → 200, row gone.
  - `test_upload_and_delete_need_admin`: student and visitor → 403 on POST upload and delete; nothing created/deleted.
  - `test_course_videos_not_public` (without the temp `MEDIA_ROOT` override): resolved `settings.MEDIA_ROOT` is not `COURSE_MEDIA_ROOT` nor one of its parents; GET `/media/courses/` → 404.
  - `test_seed_news_is_idempotent`: `call_command('seed_news')` twice → `NewsImage.objects.count() == 8`, each file exists in storage.
- [ ] **Step 2: Run, expect failure** `.venv\Scripts\python manage.py test news` → import error.
- [ ] **Step 3: Implement**
  - `detect_type(head: bytes) -> str | None` returns the extension from magic bytes (spec list).
  - `NewsListView`: `GET` AllowAny; `POST` `IsAdmin` (reuse `contact.views.IsAdmin`). Order of checks: no file → size → type. Save with `default_storage`-backed `FileField.save(name, file)`.
  - `DeleteNewsView`: delete stored file (`image.delete(save=False)`, tolerate missing), then row.
  - `seed_news`: for each file in `seed_images/` sorted by name, skip when `NewsImage.objects.filter(image='news/'+filename).exists()`; otherwise save it under its own filename (not renamed), `uploaded_at` spaced 3 days apart (first file newest, like `fixtures.ts`).
  - `makemigrations news`.
- [ ] **Step 4: Run, expect pass** full suite `.venv\Scripts\python manage.py test` OK; `makemigrations --check --dry-run` no changes.
- [ ] **Step 5: Commit** `feat(news): news images API in Django via the storage layer`

### Task 2: Frontend + docs

**Files:** Modify `frontend/src/api/http.ts`, `frontend/src/api/news.ts`, `frontend/src/pages/admin/AdminNews.tsx` (two "1 MB" texts → "5 MB"), `frontend/vite.config.ts` (`'/media': { target: apiTarget }`), `docs/PROJECT.md`.

**Interfaces:**
- Consumes: Task 1 endpoints.
- Produces: `upload<T>(url: string, field: string, file: File): Promise<T>` in `http.ts` (multipart `FormData`, CSRF header, same error handling as `request`); `news.ts` keeps `list(): Promise<NewsImage[]>`, `upload(file): Promise<string>`, `remove(id): Promise<string>`, `MAX_UPLOAD_BYTES` (now `5 * 1024 * 1024`).

- [ ] **Step 1:** Add `upload` to `http.ts` sharing the error handling with `request` (extract the response-to-result part).
- [ ] **Step 2:** `news.ts` calls the endpoints; drop mock imports.
- [ ] **Step 3: Verify** `npx tsc -b`, `npx oxlint` clean; end-to-end on a scratch DB/media dir through the Vite proxy: list (8 seeded), upload as admin, image URL served via `/media/...` (200, image content type), delete.
- [ ] **Step 4:** `docs/PROJECT.md`: step 9, News API table, storage note (local now → SeaweedFS/S3 later, why not MinIO), `seed_news` in How to run.
- [ ] **Step 5: Commit** `feat(frontend): news gallery and admin uploads call Django`
