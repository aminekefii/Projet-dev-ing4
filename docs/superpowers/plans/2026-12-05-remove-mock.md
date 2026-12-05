# Delete the frontend mock — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove the browser mock store and every copy into it, so the frontend only talks to Django.

**Architecture:** Pure deletion in `frontend/src`. No behaviour moves; the only visible change is the "Reset demo data" link going away.

**Tech Stack:** React + TypeScript (Vite), oxlint.

**Spec:** `docs/superpowers/specs/2026-12-05-remove-mock-design.md`

## Global Constraints

- No Django change. No new dependency.
- The frontend has no unit-test runner: the gate is `npm run build` (tsc -b) + `npm run lint` + a grep that finds no mock reference.

## Review Focus

- Logout must still always clear the local signed-in state even when the server is unreachable (it used to also clear the mock session).
- `currentUser()` must still return null on 401/403 and rethrow other errors.
- After an enrolment, cancel or video watched, pages must still refresh from Django (they no longer get a mirror refresh; check nothing relied on its side effect).
- The error page must still render and offer "Back to home".
- `PublicUser` must keep exactly the fields Django's `/api/auth/me/` returns (`id, email, firstname, lastname, role, createdAt`).

---

### Task 1: Delete the mock

**Files:**
- Delete: `frontend/src/api/db.ts`, `fixtures.ts`, `queries.ts`, `util.ts`
- Modify: `frontend/src/api/auth.ts` (remove `linkMockSession`, `unlinkMockSession` and their calls; `logout` keeps best-effort POST), `certifications.ts` (remove `mirror`, `refreshMirror`, their calls, `db`/`util` imports; header comment), `progress.ts`, `vouchers.ts` (remove `refreshMirror` calls/imports and the mirror comment), `index.ts` (drop `resetDemoData` export), `types.ts` (drop `UserCertification`, `CourseSection`, `CourseVideo`, `VideoProgress`, `VoucherRequest`, `Tables`, `TableName`, `DbState`; `User` + `PublicUser` become one `interface PublicUser { id; email; firstname; lastname; role; createdAt }`), `components/Footer.tsx` (remove the reset link and handler), `pages/RouteError.tsx` (remove reset link; text "This page could not be displayed. Please go back to the home page.")

- [ ] **Step 1:** Make the edits above.
- [ ] **Step 2: Run** in `frontend/`: `npm run build` — Expected: built, no TS errors.
- [ ] **Step 3: Run** `npm run lint` — Expected: no warnings or errors.
- [ ] **Step 4: Run** `grep -rnE "from '\./(db|fixtures|queries|util)'|api/(db|util)'|mirror|Mirror|resetDemoData|DbState|sessionUserId" frontend/src` — Expected: no output.
- [ ] **Step 5: Commit** `git commit -m "refactor(frontend): delete the browser mock, everything reads Django"`
