# White test on Django — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The white test runs on Django: random 5 from a per-certification bank, saved attempts, server timer, and a
`has_passed` helper for the vouchers gate; the intro page can resume a test in progress.

**Architecture:** New app `backend/whitetest` (`Question`, `Attempt`, `AttemptItem` with copied question text), rules
in `whitetest/services.py`, five APIViews under `/api/white-test/<cert_id>/`. Frontend `whiteTest.ts` switches to
Django; `WhiteTestIntro.tsx` gains Resume / Start over; white-test mock code removed.

**Tech Stack:** Django 6.1, DRF 3.18, PostgreSQL 17 (SQLite locally), React 19 + TypeScript.

**Spec:** `docs/superpowers/specs/2026-12-05-white-test-backend-design.md`

## Global Constraints

- `QUESTION_COUNT = 5`, `TIME_LIMIT_SECONDS = 600`, `PASS_PCT = 70`; `pct = round(100 * correct / 5)`, `passed = pct >= 70`.
- Messages verbatim: "Certification not found." (404), "Finish every video to unlock the white test." (403),
  "No white test available yet." (400), "No white test in progress." (404), "Please select an answer to continue."
  (400), "You do not have access to this page." (403, `IsStudent`).
- Unlocked = an `Enrolment` for that cert with `progress >= 100` (any status). Available = ≥ 5 `active` questions.
- An expired open attempt is closed (`submitted_at = started_at + 600 s`, unanswered = wrong) before **any** endpoint
  or `has_passed` uses it. Start deletes only an open attempt still in time.
- Past results read the copies on `AttemptItem`, never the live `Question`.
- `remainingSeconds` = ceiling of seconds left (rounded up, so the browser's auto-submit never fires before the server deadline).
- JSON errors use `{detail}` (courses `error()` helper style); `cert_json` from `courses/views.py` for the certification.
- Comments in the backend are in French, like the existing apps.

## Review Focus

- Student scores 4/5, leaves, returns after 10 min and presses Start → the expired attempt is kept as a pass, a fresh
  one starts. Test in Task 2 (`test_start_keeps_expired_attempt_as_finished`).
- `has_passed` on an expired, never-reopened 4/5 attempt → True. Test in Task 1 (`test_has_passed_closes_expired_attempt`).
- Admin edits a question's text after an attempt → the result still shows the old text. Test in Task 2
  (`test_result_uses_copied_question_text`).
- Double "answer" on the last question (two clicks) → one stored answer, status `submitted` both times, no 500. Test in
  Task 2 (`test_answer_after_submit_returns_submitted`).
- Not unlocked (progress 99, or not enrolled) on every endpoint → 403; unknown cert → 404. Test in Task 2
  (`test_every_endpoint_checks_unlock`).

---

### Task 1: Models, rules and admin

**Files:**
- Create: `backend/whitetest/{__init__,apps,models,services,admin,tests}.py`, `backend/whitetest/migrations/0001_initial.py` (makemigrations)
- Modify: `backend/config/settings.py` (`'whitetest'` in `INSTALLED_APPS`)

**Interfaces:**
- Produces, `whitetest/models.py`: `Question`, `Attempt`, `AttemptItem` exactly as the spec's Models section;
  `Attempt.Meta` constraint `UniqueConstraint(fields=['user','certification'], condition=Q(submitted_at__isnull=True), name='one_open_attempt')`;
  `AttemptItem.Meta.ordering = ['position']`; constants `QUESTION_COUNT`, `TIME_LIMIT_SECONDS`, `PASS_PCT`.
- Produces, `whitetest/services.py`:
  - `deadline(attempt) -> datetime` (`started_at + 600 s`)
  - `remaining_seconds(attempt, now=None) -> int` (ceil, never below 0)
  - `finish(attempt, submitted_at) -> Attempt` — counts `answer == correct`, sets `correct_count`, `passed`, `submitted_at`, saves
  - `close_if_expired(attempt, now=None) -> Attempt` — open and past deadline → `finish(attempt, deadline(attempt))`
  - `close_expired(user, certification) -> None` — applies `close_if_expired` to the open attempt if any
  - `latest_attempt(user, certification) -> Attempt | None` — after `close_expired`, newest by `started_at`
  - `is_available(certification) -> bool` — ≥ 5 active questions
  - `draw_attempt(user, certification) -> Attempt` — in a transaction: `close_expired`, delete the open attempt (if any),
    create the attempt + 5 items from `random.sample` of active questions, copying text / choices / correct
  - `has_passed(user, certification) -> bool` — `close_expired` then any `passed=True`

- [ ] **Step 1: Write tests in `whitetest/tests.py`, class `ServicesTests`** (helpers: `make_student`, `make_cert`,
  `add_questions(cert, n, active=True)`, `backdate(attempt, seconds)` updating `started_at`):
  - `test_is_available_needs_five_active` — 4 active + 3 inactive → False; 5 active → True
  - `test_draw_picks_five_distinct_active_questions_and_copies_them` — bank of 8 (2 inactive): 5 items, positions 0–4,
    distinct, none inactive, item `text`/`correct` equal the question's
  - `test_draw_deletes_open_attempt_in_time` — draw twice → 1 attempt in DB
  - `test_close_if_expired_scores_unanswered_as_wrong` — answer 4 correct, backdate 601 s → `correct_count == 4`,
    `passed is True`, `submitted_at == started_at + 600 s`; 3 correct → `passed is False` (60 %)
  - `test_remaining_seconds_rounds_up` — backdate 100.5 s → 500
  - `test_has_passed_closes_expired_attempt` — 4/5 answered, backdate 601 s, attempt still open in DB → `has_passed` True
  - `test_pass_is_permanent` — passed attempt then failed attempt → `has_passed` True
  - `test_one_open_attempt_constraint` — creating a second open attempt directly raises `IntegrityError`
- [ ] **Step 2:** `python manage.py test whitetest` (in `backend/`, venv active) → fails (app missing).
- [ ] **Step 3:** implement the models, migration, `services.py`, settings entry, and `admin.py` per the spec's Admin
  section (`AttemptAdmin` with `has_add_permission` / `has_change_permission` False, `AttemptItem` tabular inline read-only).
- [ ] **Step 4:** `python manage.py test` → all pass (existing apps too).
- [ ] **Step 5:** commit `feat(white-test): question bank and attempts models in Django`.

### Task 2: White test API

**Files:**
- Create: `backend/whitetest/{views,urls}.py`
- Modify: `backend/config/urls.py` (`path('api/white-test/', include('whitetest.urls'))` before `path('api/', …)`),
  `backend/whitetest/tests.py`

**Interfaces:**
- Consumes: Task 1 services; `IsStudent`, `cert_json` from `courses/views.py`.
- Produces (HTTP, all `IsStudent`, CSRF on POST; each first resolves the cert (404) and checks unlock (403)):
  - `GET /api/white-test/<id>/` → `{certification, questionCount: 5, available, inProgress: null | {remainingSeconds}}`
  - `POST …/start/` → 200 `{}` | 400 "No white test available yet."
  - `GET …/current/` → `{status:'none'}` | `{status:'submitted'}` | `{status:'question', index, total: 5, question, choices:{A,B,C,D}, selected: 'A'..'D' | null, remainingSeconds}`
  - `POST …/answer/` body `{choice}` → `{status:'next'|'submitted'}` | 404 "No white test in progress." | 400 "Please select an answer to continue."
  - `GET …/result/` → `{certification, correct, total: 5, pct, passed, items:[{question, choices, userAnswer, correctAnswer, isCorrect}]}` | 404

- [ ] **Step 1: Write tests, class `WhiteTestApiTests`** (CSRF client set-up as in `contact/tests.py`; student enrolled
  with `progress=100`, PCAP with 6 active questions):
  - `test_intro` — `available` True, `questionCount` 5, `inProgress` None; after start → `inProgress.remainingSeconds` in 599–600
  - `test_intro_unavailable_and_start_refused` — 4 questions → `available` False; start → 400 "No white test available yet."
  - `test_every_endpoint_checks_unlock` — progress 99 and not enrolled → 403 "Finish every video to unlock the white test."
    on all five; cert id 9999 → 404 "Certification not found."
  - `test_only_students` — admin and anonymous → 403 on intro
  - `test_full_run_pass` — start, then 5 × (current → answer correct letter): first four `next`, last `submitted`;
    `current` → `submitted`; result `correct 5, pct 100, passed True`, items in draw order
  - `test_answer_rejects_bad_choice` — `None`, `'E'`, `'a'` → 400 "Please select an answer to continue.", index unchanged
  - `test_current_resumes_same_question` — answer 2, `current` → `index 2`, `selected None`; going back is not possible
  - `test_timeout_on_current_and_answer` — backdate 601 s: `current` → `submitted`; with a new expired attempt, `answer`
    `'A'` → `submitted` and the answer is not stored
  - `test_answer_after_submit_returns_submitted` — after the 5th answer, `answer` again → `submitted`, stored answers unchanged
  - `test_answer_without_attempt` — 404 "No white test in progress."
  - `test_start_keeps_expired_attempt_as_finished` — 4 correct answers, backdate 601 s, start → 2 attempts, the old one
    `passed True`; `has_passed` True
  - `test_start_discards_attempt_in_time` — start, answer 1, start → 1 attempt, index 0
  - `test_result_404_while_open_or_none` — none → 404; open in time → 404; expired → 200
  - `test_result_uses_copied_question_text` — finish, edit the `Question` text and delete another → result shows old text, still 5 items
  - `test_result_shows_latest_attempt` — fail then pass → result `passed True`
- [ ] **Step 2:** `python manage.py test whitetest` → new tests fail (404 routes).
- [ ] **Step 3:** implement views (answer and start under `transaction.atomic` with `select_for_update` on the open
  attempt) and urls.
- [ ] **Step 4:** `python manage.py test` → all pass.
- [ ] **Step 5:** commit `feat(white-test): white test API in Django (random draw, timer, saved attempts)`.

### Task 3: PCAP question seed

**Files:**
- Create: `backend/whitetest/management/__init__.py`, `backend/whitetest/management/commands/{__init__,seed_questions}.py`
- Modify: `backend/docker-entrypoint.sh` (`python manage.py seed_questions` after `seed_courses`), `backend/whitetest/tests.py`

**Interfaces:**
- Consumes: `Question`; the `PCAP` `Certification` created by `seed_courses`.
- Produces: `python manage.py seed_questions` — 20 PCAP questions; prints how many were added; skips (with a message) if
  PCAP does not exist.

- [ ] **Step 1: Write tests, class `SeedQuestionsTests`:** `test_seed_adds_twenty_pcap_questions_once` (run twice →
  20 rows, all `active`, correct letter in A–D, 4 non-empty choices); `test_seed_without_pcap_does_nothing`.
- [ ] **Step 2:** run → fail (command missing).
- [ ] **Step 3:** write the command. Data: the 5 questions of `white-test-pcap.txt` verbatim (print / `#` / `2 + 3` /
  `str` / `def`) plus 15 new beginner Python questions in the same style (one clear correct answer, correct letters
  spread over A–D). Match on (certification, text) with `get_or_create`.
- [ ] **Step 4:** `python manage.py test` → all pass; `python manage.py seed_questions` on the dev DB adds 20, second run adds 0.
- [ ] **Step 5:** commit `feat(white-test): seed 20 PCAP questions`.

### Task 4: Frontend, resume button, docs

**Files:**
- Modify: `frontend/src/api/whiteTest.ts`, `frontend/src/pages/portal/WhiteTestIntro.tsx`, `frontend/src/api/fixtures.ts`
  (drop `QUESTION_BANKS`, `whiteTests`, bump `DB_VERSION`), `frontend/src/api/types.ts` (drop `Question`,
  `WhiteTestState`, `whiteTests` table), `docs/PROJECT.md` (step status + White test API table)

**Interfaces:**
- Consumes: Task 2 endpoints.
- Produces: `whiteTest.getIntro/start/current/answer/result` with unchanged signatures; `WhiteTestIntro` gains
  `inProgress: { remainingSeconds: number } | null`; `result()` returns `null` on `ApiError` status 404.

- [ ] **Step 1:** rewrite `whiteTest.ts` with `request` from `http.ts` (same style as `profile.ts`); keep exporting
  `TIME_LIMIT_SECONDS`, `PASS_PCT` and the types.
- [ ] **Step 2:** `WhiteTestIntro.tsx`: when `inProgress` is set, main button "Resume (m:ss left)" navigates to the take
  page without calling `start`; secondary "Start over" calls `start` then navigates. Otherwise "Start the test" as now.
  Reuse existing `wt-btn` classes.
- [ ] **Step 3:** remove the white-test mock code listed above; `grep -rn "QUESTION_BANKS\|WhiteTestState\|whiteTests" frontend/src` → no hits.
- [ ] **Step 4:** `npm run build` and `npm run lint` in `frontend/` → no errors.
- [ ] **Step 5:** manual check in Docker (`docker compose up --build -d`, app on :8088; start Docker Desktop first):
  as a demo student at 100 % PCAP: start, answer 2, go to the course page and back → "Resume" with time left, resumes
  on question 3; finish → result; "Retake" gives a different mix of questions. A cert with no questions shows
  "No white test available yet."
- [ ] **Step 6:** commit `feat(frontend): white test pages call Django, resume button`.
