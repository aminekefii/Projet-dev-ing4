# S3 storage for images and course videos — design

Date: 2026-12-05 · Status: approved (builder check done)

## Why

Step 3 of the roadmap. The graded project must run end to end in Docker like a real deployment. Today uploads live in
local folders: news images and profile photos in a Docker volume served by Nginx at `/media/`, course videos in
`backend/media/courses/` on the host (mounted read-only, served by Nginx through `X-Accel-Redirect` after Django checks
enrolment). That folder is empty on this machine, so the course player plays nothing. Real deployments keep files in
object storage (S3); this step moves every file there.

The real PCEP course is now available at `../PCEP/~Get Your Files Here !` (5 section folders "N. Title", 115 videos
"N. Title.mp4", each with "N. Title.srt", plus some `.html` link files, 2.7 GB). The PCEP course in the database today
is fake seed data (2 sections, 4 videos, no files).

## Goals

- **SeaweedFS in Docker** (new `storage` service, S3 API), hosted S3 in production with only `.env` changes.
- Two buckets:
  - `tekup-media` — **public read**: news images and profile photos. Pages link to the files directly.
  - `tekup-courses` — **private**: course videos and subtitles.
- **Videos (user decision: signed links).** `GET /api/courses/videos/<id>/stream/` keeps its checks (signed in,
  enrolled, video has a file) and answers **302 to a presigned S3 GET URL** valid **2 hours** (builder's call: the
  browser re-uses the URL for every seek; the longest PCEP video is well under an hour). The browser streams straight
  from storage; range requests (seeking) work.
- **No local file serving of videos at all (user decision).** Remove `COURSE_MEDIA_ROOT`, `COURSE_MEDIA_ACCEL`, the
  `X-Accel-Redirect` branch, the `FileResponse` fallback, Nginx `/protected-media/`, and the
  `./backend/media/courses` mounts.
- **Subtitles** (builder's call): `GET /api/courses/videos/<id>/subtitles/` keeps the same checks and returns the
  `.vtt` body itself (Django reads it from the private bucket), `Content-Type: text/vtt; charset=utf-8`. A redirect
  would make the `<track>` cross-origin, which needs CORS on the bucket plus `crossorigin` on the `<video>`.
- **Images through Django's storage API:** `NewsImage.image` and `Profile.photo` keep their `FileField`s; the default
  storage becomes S3 (`tekup-media`), and `.url` returns the public storage URL. Remove the `media` volume, Nginx
  `/media/`, and the dev `static()` media route.
- **Course import command** `python manage.py import_course "<folder>" <CERT_CODE>`:
  - section folders `^(\d+)\.\s*(.+)$`, sorted by number; video files `^(\d+)\.\s*(.+)\.mp4$`, sorted by number;
    everything else (`.html`, `.txt`) ignored;
  - keys in the private bucket: `<media_path>/<NN-section-slug>/<NN-video-slug>.mp4` and `.vtt` (slug = ASCII
    lower-case, non-alphanumerics → `-`, as v1's `slugify`); `media_path` = lower-case cert code if empty;
  - each sibling `.srt` is converted to WebVTT (header `WEBVTT`, blank line, cue timestamps `,` → `.`; UTF-8 with or
    without BOM) and uploaded as `.vtt`; a video without `.srt` gets `subtitle_filename = ''`;
  - **syncs** the certification's sections and videos in one transaction (builder check, my call): sections matched by
    `folder` key, videos by section + `filename`; matches are updated (title, position, subtitle), new ones created,
    rows not in the folder deleted (the old seed rows go, with their `VideoProgress` by cascade). Matched videos keep
    their id, so students keep their watched history on a re-run. Enrolment `progress` is recomputed for that
    certification afterwards;
  - re-runnable: an object already in the bucket with the same size is not uploaded again; prints one line per
    section and a summary;
  - **how it is run (user decision: demo on the user's PC only)**: one-off container with the folder mounted,
    `docker compose run --rm -v "<folder>:/import:ro" backend python manage.py import_course /import PCEP`, documented
    in `docker-compose.yml` comments and the report. The videos then stay in the `seaweed` volume. A fresh clone shows no
    PCEP videos until this command is run (accepted);
  - `duration_seconds` stays empty (no ffprobe in the image; the player reads the duration from the video).
- **Switching an existing install (builder check, my call):** `seed_news` uploads the file again when its row exists but
  the object is missing from storage (otherwise existing news rows point at nothing). A data migration in `accounts`
  clears `Profile.photo` (test photos are lost, user accepted), so those profiles show "no photo" instead of a broken
  image.
- **No listing of the public bucket (builder check, my call):** anonymous access to `tekup-media` is object read only
  (no `List`), so nobody can browse every student's photo URL; checked by hand after setup (anonymous GET of the bucket
  root is refused, GET of a known key works).
- **Buckets created automatically:** management command `setup_storage` (creates both buckets if missing; makes
  `tekup-media` public-read), run by `docker-entrypoint.sh` before the seeds.
- Demo seed: `seed_courses` keeps creating demo sections for certifications that have none, but must not overwrite
  PCEP after an import (builder: skip sections/videos for a certification that already has sections).
- **Report for the user:** `../UML-proj-ing4/s3-storage-explained.md`, written last, describing how storage works as
  built (same style as `database-explained.md`).

## Non-goals

- A web page to upload videos (the command is the way, as in v1).
- Copying files already in the old `media` volume (demo news images are re-uploaded by `seed_news`; test profile photos
  are lost, user accepted).
- Videos for PCAP and the other certifications (imported later with the same command); white-test questions for other
  certifications.
- CDN, video transcoding, durations.
- Running without storage: local dev without Docker needs `docker compose up -d storage` (user accepted).

## Anti-goals

- A video reachable without a valid signed link (bucket listing or anonymous read on `tekup-courses`).
- Secrets in Git: S3 keys only in `.env` (example values in `.env.example`).

## Approaches (videos)

1. **Presigned redirect (chosen by the user).** Standard on S3, identical on hosted S3, no worker held during playback.
   Cost: storage must be reachable by the browser (port 8333 locally), and a leaked link works until it expires.
2. Nginx proxies from SeaweedFS's internal filer after `X-Accel-Redirect`. Rejected: SeaweedFS-specific, production on
   real S3 would need another path, harder to configure.
3. Django streams the bytes. Rejected: each viewer holds a gunicorn worker for the whole video.

## Design

**Docker.** New service `storage`: image `chrislusf/seaweedfs` (pinned tag), command `server -s3 -s3.config=...`
with a mounted `s3.json` defining one identity with the access/secret key from `.env` (all actions) and an anonymous
identity allowed `Read:tekup-media` only. Volume `seaweed` for its data. Port `8333` published (S3 API) so the browser
can fetch signed videos and public images. `backend` depends on `storage`.

**Settings** (`env` with dev defaults so local dev works against `docker compose up -d storage`):

| Setting | Docker value | Meaning |
|---|---|---|
| `S3_ENDPOINT_URL` | `http://storage:8333` | where Django talks to S3 |
| `S3_PUBLIC_URL` | `http://localhost:8333` | what the browser can reach (public images, signed links) |
| `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY` | from `.env` | credentials |
| `S3_REGION` | `us-east-1` | signing region |
| `S3_MEDIA_BUCKET` / `S3_COURSES_BUCKET` | `tekup-media` / `tekup-courses` | buckets |
| `COURSE_LINK_SECONDS` | `7200` | signed link life |

`STORAGES['default']` = `storages.backends.s3.S3Storage` on the media bucket, `querystring_auth=False`, public URL
built from `S3_PUBLIC_URL` (path-style: `<S3_PUBLIC_URL>/<bucket>/<key>`). `STORAGES['courses']` = S3Storage on the
courses bucket (internal endpoint; used for upload, existence/size checks and reading subtitles).

**Signed links.** Helper `courses.storage.signed_video_url(key) -> str` builds a boto3 client with
`endpoint_url = S3_PUBLIC_URL`, path-style addressing, signature v4, and calls
`generate_presigned_url('get_object', Params={'Bucket', 'Key'}, ExpiresIn=COURSE_LINK_SECONDS)`. Signing is offline;
the host in the signature is the public one the browser uses.

**Views.** `protected_file` splits into the stream view (302 to the signed URL; 404 if the video has no filename or the
certification no `media_path`; no storage round-trip) and the subtitles view (404 if no subtitle filename or the object
is missing; else the body). Existing 403 messages stay.

**Tests** never need SeaweedFS: override `STORAGES` with Django's `InMemoryStorage` for both aliases; presigning works
offline with test credentials. Cover: redirect target (bucket, key, `X-Amz-Expires=7200`), 403 not signed in / not
enrolled, 404 no file; subtitles body and content type, 404 missing object; import of a temporary folder (2 sections,
3 videos, one without `.srt`, an `.html` ignored, a BOM `.srt`): sections/videos/keys/titles/order, VTT content,
re-run uploads nothing new and does not duplicate rows, old sections replaced, progress recomputed; `setup_storage`
idempotent (with a stubbed client); news upload and profile photo URLs start with the public media URL.

## Left to the builder

Exact SeaweedFS tag and `s3.json` layout, how `setup_storage` sets public-read (bucket policy vs relying on the
anonymous identity), package versions (`django-storages[s3]`, `boto3`), helper file layout, and updating
`architecture-notes.txt` / compose comments.
