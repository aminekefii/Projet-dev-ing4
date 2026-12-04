# News images on Django — design

Date: 2026-12-04 · Status: approved

## Why

Move the homepage news gallery from the browser mock (`frontend/src/api/news.ts`) to Django. It is the first feature
that stores real files, so it is also where the storage decision lands: code goes through Django's storage layer so
the same code runs on a local folder (dev), SeaweedFS (Docker validation, later step) and a hosted S3 (deployment).
Behaviour follows v1 `../Project/admin-news.php` and `index.php`.

## Goals

- Public list of news images, newest first (homepage carousel).
- Admin upload: JPG / PNG / WEBP / GIF, max 5 MB, type detected from the file content (v1 `finfo`), stored as
  `news_<unix time>_<8 hex>.<ext>`.
- Admin delete: removes the row and the stored file.
- Messages (v1): "The file is too large (max 5 MB).", "Unsupported format. Use JPG, PNG, WEBP or GIF.",
  "Image uploaded — it's now live on the homepage.", "Image removed.", "File not found.".
- Demo images seeded through the storage layer.

## Non-goals

- SeaweedFS / S3 settings and the Docker setup (next step). Image resizing, captions, ordering by hand.

## Approaches (storage)

1. **Django storage layer + local folder now, S3 (SeaweedFS in Docker, hosted S3 in production) later (chosen).**
2. MinIO in Docker: official community edition is archived (GitHub archived 2026-04-24, Docker Hub image 404,
   last release 2025-10-15), so rejected.
3. Docker volume served by Nginx only: simplest, but not how a real deployment stores files.

## Design

- App `news`, model `NewsImage`: `image` FileField (`upload_to='news/'`), `size_bytes`, `uploaded_at` (auto);
  ordering newest first. JSON = frontend `NewsImage`: `id, name` (file basename), `url` (storage URL),
  `sizeBytes`, `uploadedAt`. Registered in the Django admin.
- Endpoints: `GET /api/news/` (anyone) → list; `POST /api/news/` (admin, multipart field `image`) → 201
  `{message}`; `POST /api/news/<id>/delete/` (admin) → 200 `{message}`, unknown id 404 "File not found.".
- Settings: `MEDIA_ROOT = BASE_DIR / 'media' / 'public'`, `MEDIA_URL = '/media/'`; Django serves it in DEBUG;
  Vite proxies `/media`. Course videos stay in `media/courses/`, outside `MEDIA_ROOT`, so they are never public.
- Frontend: `http.ts` gets `upload(url, field, file)`; `news.ts` calls Django; admin page text says 5 MB.
- `seed_news`: the 8 demo photos move (git mv) from `frontend/public/assets/images/news/` to
  `backend/news/seed_images/`; the command saves them through the storage layer, idempotent.

## Builder notes (my calls)

- No file in the request → 400 "Please choose an image to upload." (v1 relied on the browser's `required`).
- Type detection by magic bytes (JPEG `FF D8 FF`, PNG `89 50 4E 47 0D 0A 1A 0A`, GIF `GIF87a`/`GIF89a`,
  WEBP `RIFF....WEBP`), no new dependency.
- The mock's `news` fixture table stays (unused) to avoid touching the mock store format.
