# White test on Django — design

Date: 2026-12-05 · Status: draft (builder check done)

## Why

Step 2 (backend gaps vs the PHP project) continues with the white test: the three white-test pages still run on the
browser mock. v1 (`../Project/white-test*.php`) kept the test in the PHP session and never saved results, so its
final-exams page said "pass the white test" but only checked 100 % progress. In v2 the white test becomes a **real
gate**: the next feature (vouchers) will only offer a voucher for a certification whose white test the student has
passed. Saved attempts also feed the dashboards / stats feature after that.

## Goals

- Same rules as v1: **5 questions**, **10 minutes** (timer kept by the server), pass at **≥ 70 %** (4 / 5),
  unlocked at **100 % course progress**, one question at a time, auto-submit when time runs out, result page shows the
  correct answer for each wrong question, unlimited retakes.
- **Question bank per certification, of any size; each attempt draws 5 at random** (user decision), so reading the
  answers after a failed attempt does not give away the next one.
- **Certifications with fewer than 5 active questions are blocked** (user decision): "No white test available yet.",
  and (in the vouchers feature) no voucher.
- **Every attempt is saved**: who, which certification, when, the 5 questions drawn (as they were at the time), each
  answer, score and passed.
- **A pass is permanent**: retaking for practice afterwards is allowed; a later fail does not remove the pass.
- **Leaving mid-test** keeps the attempt open: coming back resumes on the same question with the remaining time.
  Pressing "Start" again **discards** the open attempt (deleted, not counted as a fail — user decision) and starts a
  fresh one.
- Admins manage questions in the **Django admin** (`/django-admin/`).
- **Resume button** (user decision): when a test is in progress, the intro page offers "Resume (m:ss left)" as the main
  button and "Start over" beside it. Otherwise the take and result pages do not change; `frontend/src/api/whiteTest.ts`
  switches from the mock to Django, keeping its exported functions and types (the intro type gains one field).

## Non-goals

- The voucher gate itself (next feature; this one only provides the `has_passed` helper it will call).
- A React admin page for questions, attempt history pages, stats (dashboards feature).
- A wait time between attempts, question types other than single-choice A–D, per-certification time limit / size.
- Deleting the rest of the frontend mock (last step of step 2).

## Anti-goals

- A gate that can be passed by failing once and copying the answers (the reason for the random draw).
- Past results changing when an admin edits or deletes a question.
- The browser deciding the time: the client timer is display only.

## Approaches

1. **New `whitetest` app, one row per question in each attempt (chosen)**: `Question`, `Attempt`, `AttemptItem`
   (copy of the question text / choices / correct letter at draw time + the answer). Database-checked, easy to query
   for stats (pass rate per certification, most-missed question), same layout as the `contact` and `news` apps.
2. Same app, but the 5 questions and answers in one JSON field on `Attempt`: fewer tables, but stats per question are
   awkward and the database checks nothing.
3. Attempt in the login session (as v1), only the final result saved: lost when the session ends, cannot resume
   elsewhere, and no simpler once results are saved anyway. Dropped.

## Design

### Models (`backend/whitetest/`)

- `Question`: `certification` (FK `courses.Certification`, cascade, `related_name='questions'`), `text` (TextField),
  `choice_a` … `choice_d` (CharField 300), `correct` (CharField 1, choices A–D), `active` (bool, default True),
  `created_at`. Inactive questions are never drawn.
- `Attempt`: `user` (FK user, cascade), `certification` (FK, cascade), `started_at`, `current_index` (0–4),
  `submitted_at` (null while open), `correct_count` (null while open), `passed` (null while open). Constraint: at most
  one open attempt (`submitted_at IS NULL`) per user and certification.
- `AttemptItem`: `attempt` (FK, cascade, `related_name='items'`), `position` (0–4), `question` (FK `Question`,
  `SET_NULL`, nullable — kept for stats, cleared if the question is deleted), copies `text`, `choice_a` … `choice_d`,
  `correct`, and `answer` (CharField 1, blank = not answered). Unique (`attempt`, `position`).
- Constants: `QUESTION_COUNT = 5`, `TIME_LIMIT_SECONDS = 600`, `PASS_PCT = 70`.
- Helper `has_passed(user, certification) -> bool`: any attempt with `passed=True`. Used by vouchers next.

### Rules

- **Unlocked** = the student has an enrolment for the certification with `progress >= 100` (status `in_progress` or
  `earned`). Otherwise 403 "Finish every video to unlock the white test." (same message as the mock; the page sends
  the student back to the course, as v1). Unknown certification → 404 "Certification not found.".
- **Available** = at least 5 active questions.
- **Expiry — an expired attempt is finished, whether or not anyone comes back to it.** An open attempt whose
  `started_at + 600 s` has passed is closed (`submitted_at = started_at + 600 s`, unanswered questions count as wrong,
  score computed) **before** any endpoint uses it — intro, start, current, answer, result — and inside `has_passed`.
  So "Start" only discards an attempt that still has time left, and a student who scored 4/5 then closed the tab
  keeps the pass. (Claude's call after the builder check: the "discard" decision was about a test still running.)
  An answer sent after the deadline is not stored (as v1).
- **Score**: `pct = round(100 × correct / 5)`, `passed = pct >= 70`.
- **Random draw**: 5 distinct active questions, random order, picked when the attempt starts.
- Answer and start run in a transaction that locks the attempt row, so a double click cannot store two answers or
  skip a question.

### API (students only — `IsStudent`, "You do not have access to this page."; CSRF on POST)

All under `/api/white-test/<cert_id>/`. JSON shapes match the types already exported by `whiteTest.ts`.

| Method & path | Does | Returns |
|---|---|---|
| `GET …/` | intro | `{certification (cert_json), questionCount: 5, available, inProgress: null \| {remainingSeconds}}` — `inProgress` set when an attempt is open and in time |
| `POST …/start/` | discard any open attempt, draw 5, start the clock | 200 `{}`; 400 "No white test available yet." if not available |
| `GET …/current/` | the question to answer now | `TakeView` (see note): `{status:'none'}`, `{status:'submitted'}`, or `{status:'question', index, total, question, choices:{A,B,C,D}, selected, remainingSeconds}` |
| `POST …/answer/` `{choice, index}` | store the answer, move on; last one submits | `{status:'next'\|'submitted'}` (`'submitted'` also when the latest attempt is already finished, as the mock); 404 "No white test in progress." if no attempt; 400 "Please select an answer to continue." if `choice` is not A–D or `index` is missing/not an int (checked after expiry); an `index` different from the current question (duplicate POST) stores nothing and returns `'next'` |
| `GET …/result/` | the latest attempt, if submitted (or just expired) | `ResultView`: `{certification, correct, total, pct, passed, items:[{question, choices, userAnswer, correctAnswer, isCorrect}]}`; 404 if the latest attempt is still open or there is none |

All four of intro / start / current / answer / result check "unlocked" first (403 / 404 as above).

Note on `current`: it looks at the student's **latest** attempt for that certification — open and in time →
`question`; open but expired → close it, `submitted`; submitted → `submitted`; none → `none`. This is the mock's
behaviour. `remainingSeconds` is rounded **up**, so the browser's auto-submit never fires before the server deadline.

### Frontend

- `WhiteTestIntro.tsx`: if `inProgress` is set, the main button is "Resume (m:ss left)" → goes to the take page
  without calling start; a secondary "Start over" calls start (discards the open attempt) then goes to the take page.
  Otherwise unchanged ("Start the test").

- `whiteTest.ts` calls Django with `request` from `http.ts`; `result()` turns a 404 into `null` (the page then sends
  the student to the intro, as now). Keep exporting `TIME_LIMIT_SECONDS`, `PASS_PCT`, `WhiteTestIntro`, `TakeView`,
  `ResultView`, `ResultItem`.
- Remove white-test-only mock code: `QUESTION_BANKS` (fixtures), `Question` / `WhiteTestState` types and the
  `whiteTests` table; bump `DB_VERSION` in `db.ts` so an older saved mock state is reset instead of crashing.

### Admin

- `Question`: list shows certification, start of the text, correct letter, active; filters by certification and active;
  search on text.
- `Attempt`: read-only list (student, certification, started, submitted, score, passed) with its 5 items inline,
  filter by certification and passed. No add / edit (attempts are records).

### Seed data

- `seed_questions` management command, safe to run again (matches on certification + text), questions written in the
  command's own code (`../white-test-pcap/` is outside the repo and the Docker build): the 5 existing PCAP
  questions (from `white-test-pcap.txt`) plus about 15 more beginner PCAP questions in the same style,
  about 20 in total. Added to `docker-entrypoint.sh` with the other seed commands. **The user reviews the new
  questions before merging.** No other certification gets questions (they stay blocked until an admin adds some).

### Docs

- `docs/PROJECT.md`: step status + White test API table.

## Calls made by Claude (not discussed)

- Cancelling an enrolment keeps the attempts; re-enrolling and reaching 100 % again keeps an earlier pass.
- `questionCount` in the intro is always 5 (the draw size), not the bank size.
- When an admin deactivates questions so a bank drops below 5, an attempt already open carries on (its questions are
  copied); new attempts are blocked.

## Left to the builder

Test layout, serializer vs plain dicts, exact admin layout, the wording of the 15 new PCAP questions (reviewed by the
user), how the random draw is done.
