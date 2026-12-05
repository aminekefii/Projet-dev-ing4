# Delete the frontend mock — design (short)

Date: 2026-12-05 · Status: approved

**Why:** every page now reads Django (dashboards/stats were the last, 2026-12-05). The browser mock (`db.ts`,
`fixtures.ts`) is only kept alive by copies nobody reads: a mock user + session linked at each login, and `mirror()`
copying enrolments. It costs extra requests and leaves a fake data path in the graded project.

**Goals:** delete `frontend/src/api/db.ts`, `fixtures.ts`, `queries.ts`, `util.ts`; remove `mirror` / `refreshMirror`
(`certifications.ts`, `progress.ts`, `vouchers.ts`) and the mock session in `auth.ts`; drop mock-only types in
`types.ts` (`User` becomes a standalone `PublicUser`); remove the "Reset demo data" link (footer, error page) and the
error page's "demo data may be damaged" line; fix comments that say the app still runs on the mock.

**Non-goals:** any Django change; clearing the old mock entry left in a browser's localStorage (harmless).

**Approaches:** (1) delete outright (chosen) — nothing reads the mock; (2) keep the mock behind a flag for offline demos —
rejected, Docker runs the full stack and a second data path is what this step removes.

**Done when:** `npm run build` and `npm run lint` pass, and no source file references `db`, `fixtures`, `queries`,
`util`, `mirror`, `resetDemoData`.
