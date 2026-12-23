---
name: verify-folio
description: Verify a Folio change before calling it done. Runs the Python and frontend test suites, the TypeScript check and a production build, then audits every main screen at 1280px and 380px in dark and light themes (sideways overflow, bright surfaces in dark mode, low-contrast text, page errors) against an isolated service with a temporary data folder. Run once at the end of a job that changed backend/, src/, scripts/ or styles. For a small edit, check only what changed (AGENTS.md, How much to check).
argument-hint: "[--quick | --ui-only | --changed [BASE]] [--widths 1280,380] [--themes dark,light] [--out DIR] [--api-port N --ui-port N] [--no-sample]"
---

# Verify Folio

Run from the repository root:

```bash
node .claude/skills/verify-folio/scripts/verify.mjs $ARGUMENTS
```

- No arguments: everything (about 2 minutes).
- `--quick`: tests and type check only, for backend-only changes.
- `--ui-only`: build and UI audit only, for CSS/TSX-only changes after tests already passed.
- `--changed [BASE]`: choose the checks from `git diff` against BASE (default `origin/main`, else
  `main`) plus uncommitted and untracked files. `backend/` or Python tests run the Python suite;
  `src/`, `tests/*.mjs`, `scripts/*.mjs`, hooks or `package.json` run the frontend tests and type
  check; `src/`, `public/`, `vite.config.ts` or the dark-theme script also run build + UI audit.
  Docs, CI and launcher-only changes verify nothing and pass. Add `--quick` to skip the UI audit.
- `--out DIR`: screenshots, `audit.json`, `summary.json` and `summary.md` are written there (CI
  uploads it as an artifact). `--summary FILE.md` writes the markdown elsewhere; when
  `GITHUB_STEP_SUMMARY` is set it is appended to that file.

Exit codes: 0 everything passed; 1 a check failed (tests, type check, build, UI problems); 2 only
the UI audit could not run (Playwright missing, port busy) and nothing else failed.

The script never touches `data/` or a running Folio. It starts the service with
`--data-dir <temp> --no-network` on ports 18766 (API) and 14173 (UI), serves its own build,
and stops both when done. Several runs at once (parallel agents) must each pass distinct
`--api-port` and `--ui-port`. If either port is busy, stop whatever holds it and re-run;
do not point the audit at port 8766 or 4173.
Before the screenshots it seeds that temp dir (only it) with labelled TEST data: ZZTEST1-3
("Test company N (sample data)"), three holdings and 260 daily bars each with source
`sample (test data)`, so portfolio panels are audited with data. It also seeds a sold ZZTEST4, 7 rules, 13 saved headlines/filings
(one 150-character and two 60-character unbroken titles), 12 saved alerts, notes, documents and a diary entry (all "(test data)", URLs under
`https://example.com/sample-test/`), and the audit also shoots Alerts with "All alerts" and the Reports library and Documents tabs.
`--no-sample` audits the empty state.

If Playwright is missing locally, either `npm i -D playwright && npx playwright install chromium`
or run `--quick` and check the UI with the Playwright MCP plugin at both widths.

## Reading the result

The last block is JSON. Report from it, don't paraphrase from memory:

- `steps[].ok` and the test counts in `tail`.
- `UI audit.problems`: any entry is a failure (overflow, a bright surface in dark mode,
  a page error, dialog content clipped at its edge). Name the screen and the element. The audit also opens the
  company detail modal for ZZTEST1 (`<theme>-<width>-company-modal.png`, tall viewport, one future TEST event seeded).
- `lowContrastByScreen`: counts per screen. Compare with the previous run rather than
  treating every hit as a regression; light mode has known low-contrast labels.
- Screenshots are in the `screenshots` folder. Open the ones for screens you changed and
  look at them before claiming a visual fix. Send the user the one or two that show it.

Then write the update the way AGENTS.md asks: what changed, what you checked (with the
numbers), what is still unverified (e.g. "no market-data keys, so charts had no prices").
