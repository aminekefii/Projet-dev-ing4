# Student profile on Django — design

Date: 2026-12-04 · Status: approved

## Why

Step 2 (backend gaps vs the PHP project) starts with the profile: the Profile page still reads and writes the browser
mock. Behaviour follows v1 `../Project/profile.php`. It is also the second kind of uploaded file (after news), so step 3
(S3) covers every upload.

## Goals

- Students read their profile and save phone and address; they upload a profile photo.
- Same JSON shape as the frontend's `ProfileView` (`frontend/src/api/profile.ts`), so `Profile.tsx` does not change.
- Photo: JPG / PNG / WEBP, max 5 MB (mock: 1 MB), type detected from the file content, previous photo deleted.
- Messages (v1): "Profile saved.", "Photo updated.", "The file is too large (max 5 MB).",
  "Unsupported format. Use JPG, PNG or WEBP.", "Upload failed. Please try again." (no file).

## Non-goals

- Changing the password (v1's link went nowhere), editing name / email (read-only, as v1), admins using this page.

## Approaches

1. **`Profile` model in `accounts`, one-to-one with the user (chosen)**: mirrors v1's `profiles` table, keeps `User`
   about signing in.
2. Phone / address / photo as columns on `User`: fewer joins, but mixes profile data into the auth model.
3. Photo served through Django (private): more work for little gain; a random part in the file name already stops
   people guessing another student's photo URL.

## Design

- `accounts.Profile`: `user` (OneToOne, primary key, cascade), `phone` (CharField 50, blank), `address` (CharField 255,
  blank), `photo` (`FileField`, not ImageField: no Pillow needed; `upload_to='avatars/'`, blank), `updated_at` (auto_now). Created on first
  use (`get_or_create`). Registered in the Django admin.
- Shared helper: `detect_type(head)` moves from `news/views.py` to `config/uploads.py`; news and accounts import it.
- Endpoints (students only — `IsStudent`, "You do not have access to this page."; CSRF on POST):
  - `GET /api/auth/profile/` → `{user (PublicUser), studentId 'TU-00001', phone, address, photo (url or null),
    earnedCount (enrolments with status earned), memberSince (year of date_joined)}`.
  - `POST /api/auth/profile/` JSON `{phone, address}` → trimmed; empty stored as ''. Non-object body → 400
    "Could not save your profile. Please try again."; phone > 50 chars → 400 "Phone number is too long (max 50
    characters)."; address > 255 → 400 "Address is too long (max 255 characters)." (my call: v1 relied on MySQL).
    Success 200 `{message: "Profile saved."}`.
  - `POST /api/auth/profile/photo/` multipart field `photo` → checks as above; stored as
    `avatars/user_<id>_<unix time>_<8 hex>.<ext>`; old file deleted after the new one is saved. 200
    `{message: "Photo updated."}`.
- Frontend: `profile.ts` calls Django (`request`, `upload` from `http.ts`); the 1 MB mock limit goes.
- Docs: `docs/PROJECT.md` step + Profile API table.

## Left to the builder

Test layout, serializer vs plain dict for the JSON.
