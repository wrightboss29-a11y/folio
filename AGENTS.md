# Folio — instructions for coding agents

Folio is Wright's private stock monitor: a React/TypeScript UI (`src/`), a Python
service (`backend/`, mostly standard library) with SQLite, a Tauri desktop shell
(`src-tauri/`), and a Claude desktop-app bundle (`claude-desktop/`).
History and verified behavior live in `STATUS.md` (newest entry first) and `docs/`.

## Hard rules

- **Never touch runtime data**: `data/`, `*.sqlite3*`, `*.db`, `access-key.txt`,
  `.env*` (except `.env.example`), saved credentials, holdings, history, schedules,
  settings. Use a throwaway `--data-dir` for anything that starts the service.
- **Schema changes are additive only** (new tables/columns, `IF NOT EXISTS`). Never drop,
  rename or rewrite existing user rows. A user's saved list always wins over seed data.
- **Never invent prices or fill gaps with fake data.** Missing data shows an explicit
  empty state ("no intraday data", "—"). Sample/test data must be labeled as such.
- **No buy/sell calls and no order execution**, in code, copy or reports.
- **Keep each file's existing line endings.** Many files are CRLF, some LF, one is mixed.
  Edit in place; never rewrite a whole file just to change a few lines.
- Do not add dependencies or external data sources without saying so.

## How much to check

Check what you changed, once, and say what you did not check.

| Change | Check |
|---|---|
| Docs, copy, comment | Read it. No tests. |
| Styling or one component | That screen at 1280px and 380px (dark too if colors changed), see below; `npx tsc -b` if TSX changed. |
| Backend or logic | The matching test files only. |
| End of a job with several changes | The full check once: `/verify-folio --changed <commit the job started from>`. |
| Data, schema, migrations, backups, imports | As much as needed, including a test that existing rows survive. |

To look at one screen, start `node .claude/skills/verify-folio/scripts/verify.mjs --serve` in the
background (TEST data, temp folder, http://127.0.0.1:14173), screenshot it, then stop that process.

Do not re-run passing tests, benchmark, or compare old and new unless asked. CI runs every suite
on each push (`.github/workflows/checks.yml`).

The full suites:

```bash
python -m pytest tests -q
TZ=America/New_York node --experimental-strip-types --test tests/*.test.mjs
npx tsc -b && npx vite build --outDir /tmp/folio-dist --emptyOutDir
```

Known quirks:
- `calendar_filters.test.mjs` "upcoming agenda…" only passes with `TZ=America/New_York`.
- `pywebpush` (optional Web Push) may not build on Linux; trafilatura is optional and its
  test skips when missing.

## Where things are

| Area | Files |
|---|---|
| Service entry, API routes | `backend/server.py` (`python -m backend.server --data-dir DIR`) |
| Storage, migrations | `backend/store.py` |
| Feeds, calendars, prices | `backend/providers.py`, `backend/market_price_feeds.py` |
| AI research queue | `backend/research/engine.py`, `backend/research/evidence_history.py` |
| UI shell, views | `src/main.tsx`, `src/App.tsx`, one component per `src/*.tsx` |
| Styles | `src/style.css` + one CSS file per feature |
| Dark theme | **generated** by `scripts/dark-theme.mjs` (PostCSS plugin in `vite.config.ts`) |
| Mobile fixes | `src/mobile-topbar.css` |
| Desktop app bundle | `claude-desktop/build.sh` → `claude-desktop/pub` |
| Native installers | `src-tauri/`, `.github/workflows/desktop.yml` (tags `v*`) |

## Dark theme

Write styles for light mode only. The build adds a `html[data-theme="dark"]` twin after
every rule that sets a color. CSS cannot reach inline `style={{ color }}` or SVG
`fill`/`stroke` attributes in TSX: prefer CSS classes; otherwise add an override in
`src/dark-mode.css`. Never reintroduce a `filter: invert()` theme.

## Updates

Keep updates short: what changed, what you checked, what is still unverified.
Add a dated entry to the top of `STATUS.md` for user-visible changes.
