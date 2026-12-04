# Student profile on Django — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Profile page reads and saves phone, address and photo through Django.

**Architecture:** `accounts.Profile` (one-to-one with `User`), two APIViews under `/api/auth/profile/`, photo through
`default_storage` like news. Shared `detect_type` in `config/uploads.py`. Frontend `profile.ts` switches to Django.

**Tech Stack:** Django 6.1, DRF 3.18, React 19 + TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-04-profile-backend-design.md`

## Global Constraints

- Messages verbatim: "Profile saved.", "Photo updated.", "The file is too large (max 5 MB).",
  "Unsupported format. Use JPG, PNG or WEBP.", "Upload failed. Please try again.",
  "Could not save your profile. Please try again.", "Phone number is too long (max 50 characters).",
  "Address is too long (max 255 characters).", "You do not have access to this page."
- Max photo `5 * 1024 * 1024` bytes. GIF is refused for photos.
- Stored name `avatars/user_<id>_<unix seconds>_<8 lowercase hex>.<jpg|png|webp>`.
- Only `default_storage` / FieldFile APIs (S3 later).

## Review Focus

- GIF (or text renamed `.png`) as photo → "Unsupported format. Use JPG, PNG or WEBP." Test in Task 1.
- Replacing a photo deletes the old file; a missing old file does not 500. Test in Task 1.
- Admin or anonymous → 403 on all three. Test in Task 1.
- Non-object JSON body (list) → 400, nothing saved. Test in Task 1.
- Student without a Profile row yet → GET works with empty strings and `photo: null`. Test in Task 1.

---

### Task 1: Backend profile API

**Files:**
- Create: `backend/config/uploads.py`, `backend/accounts/migrations/000N_profile.py` (makemigrations)
- Modify: `backend/news/views.py` (import `detect_type`), `backend/accounts/{models,views,urls,admin,tests}.py`

**Interfaces:**
- Produces (HTTP): `GET /api/auth/profile/` → `{user, studentId, phone, address, photo, earnedCount, memberSince}`;
  `POST /api/auth/profile/` → 200 `{message}` / 400 `{detail}`; `POST /api/auth/profile/photo/` → 200 `{message}` /
  400 `{detail}`.

- [ ] **Step 1:** tests in `accounts/tests.py` class `ProfileTests` (MEDIA_ROOT overridden to a temp dir):
  `test_get_without_profile_row` (phone '', address '', photo None, studentId `TU-%05d`, memberSince year,
  earnedCount counts only `earned` enrolments), `test_update_trims_and_saves`, `test_update_rejects_too_long`,
  `test_update_rejects_non_object_body`, `test_photo_upload_and_replace_deletes_old`, `test_photo_rejects_gif_and_fake`,
  `test_photo_too_large` (5 MB ok, +1 refused), `test_photo_missing_file`, `test_only_students` (admin + anonymous 403).
- [ ] **Step 2:** run `python manage.py test accounts` → new tests fail.
- [ ] **Step 3:** implement model + migration, `config/uploads.py`, views, urls, admin; news imports the helper.
- [ ] **Step 4:** `python manage.py test` → all pass. Commit `feat(profile): profile API (phone, address, photo) in Django`.

### Task 2: Frontend and docs

**Files:**
- Modify: `frontend/src/api/profile.ts`, `docs/PROJECT.md`

**Interfaces:**
- Consumes: Task 1 endpoints. `profile.get/update/updatePhoto` keep their signatures.

- [ ] **Step 1:** `profile.ts` uses `request` / `upload` from `./http`; no `db` import; `MAX_UPLOAD_BYTES = 5 MB`.
- [ ] **Step 2:** `npm run build` (type-check) passes; check in the running app (Docker :8088 rebuilt): sign in as
  user1, save phone/address, upload photo, reload — values and photo persist.
- [ ] **Step 3:** PROJECT.md step 11 + Profile API table. Commit `feat(frontend): profile page calls Django`.
