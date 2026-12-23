# Developing Folio

Read `AGENTS.md` first (hard rules: no runtime data, additive schema changes, no invented data, no trade
calls, keep line endings). `docs/ARCHITECTURE.md` explains how the pieces fit.

## Setup

You need Node.js, pnpm, Python 3.11+ and git. Verified in CI and in this repo's tooling session: Node 22 with
pnpm 10 (`.github/workflows/checks.yml`); the desktop release workflow uses the same versions. Rust is only
needed for the Tauri shell (`pnpm desktop:dev`, `pnpm desktop:build`).

```bash
pnpm install --frozen-lockfile
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pytest   # pywebpush may fail to build: it is optional
```

| | macOS | Linux | Windows (PowerShell) |
|---|---|---|---|
| Python | `python3` (3.11+ from python.org or Homebrew) | `python3` | `py -3` or `python`; venv python is `.venv\Scripts\python.exe` |
| Service | `.venv/bin/python -m backend.server --data-dir /tmp/folio-dev` | same | `.venv\Scripts\python.exe -m backend.server --data-dir $env:TEMP\folio-dev` |
| UI dev server | `pnpm dev` (port 5173, proxies `/api` to 8766) | same | same |
| Launchers | `scripts/Open Folio.command` | `scripts/start-service.sh` | `scripts/Open-Folio-Windows.cmd` |

Always give the service a throwaway `--data-dir` while developing (add `--no-network` to stop every
collector); never point it at real data. Open `http://127.0.0.1:5173` (dev) or `http://127.0.0.1:8766` after
`pnpm build` (the service serves `dist/`). A fresh data folder generates `access-key.txt`; the local app
signs in automatically from loopback.

Optional environment variables (the service reads the process environment; it does not load `.env`):

| Variable | Effect |
|---|---|
| `STOCK_MONITOR_TOKEN` | Use this access key instead of the generated `access-key.txt` |
| `FOLIO_ALLOWED_ORIGINS` | Extra allowed browser origins, comma separated |
| `MASSIVE_API_KEY`, `ALPACA_API_KEY_ID`, `ALPACA_API_SECRET_KEY` | Provider keys (normally saved in Settings instead) |
| `VAPID_SUBJECT` | `mailto:` contact for Web Push |
| `FOLIO_LOCAL_URL`, `FOLIO_LOCAL_ENGINE` | Loopback model endpoint (default `http://127.0.0.1:11434`; `llamacpp` for llama.cpp) |
| `FOLIO_AI_NODES`, `FOLIO_WORKER_TOKEN` | Extra AI nodes (`https://*.ts.net` only) and the token for `backend/research/worker.py` |
| `FOLIO_DATA_DIR`, `FOLIO_PYTHON` | Used by `scripts/Open Folio.command` |

## Tests and checks

| Command | What it runs |
|---|---|
| `pnpm run test:py` | `python -m pytest tests -q` (the tests are `unittest` classes; `python -m unittest discover -s tests` also works) |
| `pnpm run test:frontend` | Every `tests/*.test.mjs` with `TZ=America/New_York` on any OS (one calendar test fails in other time zones) |
| `pnpm run test:all` | Both of the above |
| `pnpm run build` | `tsc -b && vite build` (the type check and the production build) |
| `pnpm run check:lines` | Files pinned in `.gitattributes` must be LF in the index (`scripts/check-line-endings.mjs`) |
| `pnpm run build:desktop` | Builds the Claude desktop-app bundle and runs `claude-desktop/check-bundle.mjs` |
| `pnpm run verify` | Everything below (`/verify-folio`) |

New frontend tests go in `tests/<topic>.test.mjs` and import pure `.ts`/`.mjs` helper modules; Node runs them
with `--experimental-strip-types`, so no build step. Python tests go in `tests/test_<topic>.py`.

### verify

`node .claude/skills/verify-folio/scripts/verify.mjs [flags]` (or the `pnpm run verify*` scripts) runs the
Python and frontend suites, the type check, a production build, then audits each screen at 1280px and 380px,
dark and light (92 screens in the last run, including the company detail modal for ZZTEST1, Updates, and Market screen with Pinned tickers and More open; `summary.json` has the count), against an isolated service on
spare ports with a temporary data folder. That folder is seeded through the API with clearly labelled sample
data: three holdings `ZZTEST1` to `ZZTEST3` ("Test company N (sample data)", group "Sample (test data)") with
about 260 daily bars whose source is `sample (test data)`, so the panels have something to draw. It exists only
in the temp folder; never copy it elsewhere. It also holds labelled TEST rules, headlines, alerts, notes and documents (long and unbroken titles) so populated panels are audited.

| Flag | Meaning |
|---|---|
| `--quick` | Tests and type check only |
| `--ui-only` | Build and UI audit only |
| `--changed [BASE]` | Pick the checks from the files changed since BASE (default `origin/main`) and uncommitted files |
| `--no-sample` | Skip the sample data and audit the empty state |
| `--out DIR` | Keep screenshots, `audit.json`, `summary.json`, `summary.md` in DIR |
| `--api-port N --ui-port N` | Needed when several runs happen at once (parallel agents); defaults 18766 and 14173 |

Exit codes: 0 passed, 1 a check failed, 2 only the UI audit could not run. The UI audit needs Playwright,
which is not a project dependency: `npm install -g playwright && playwright install chromium` (the script
also finds a local install). Without it, use `--quick` and check the UI by hand at both widths.

### Local git hooks

`pnpm run hooks:install` installs a pre-commit hook (line endings of staged files) and a pre-push hook
(`verify --changed --quick`) in your clone. `--no-verify` skips them once; `node scripts/install-git-hooks.mjs
--uninstall` removes them. A hook you wrote yourself is never overwritten.

## Dark theme rules

Write styles for light mode only. `scripts/dark-theme.mjs` (a PostCSS plugin, see `vite.config.ts`) emits an
`html[data-theme="dark"]` twin after every rule that sets a color, remapped in OKLab: surfaces go dark, text
goes light, hues stay (gains green, losses red). It skips rules that already mention `data-theme` and
`market-screen.css` / `dark-mode.css`, which are hand-written.

- Colors set outside CSS (inline `style={{ color }}`, SVG `fill`/`stroke` attributes) are not reached: use a CSS
  class, or add an override to `src/dark-mode.css`.
- Markers and bars that are an empty element filled with a color (allocation bars, range marker, alert strip)
  use `color: X; background: currentColor`. The dark twin remaps `color`, and `currentColor` follows it; a bare
  `background: X` on a tiny element may be skipped or left bright. See `src/insight-panels.css`.
- Never bring back a `filter: invert()` theme. `claude-desktop/check-bundle.mjs` fails a bundle that has one.
- Check both themes at 1280px and 380px; `verify` flags sideways overflow, bright surfaces in dark mode and
  page errors, and counts low-contrast text per screen (compare with the previous run; light mode has known
  low-contrast labels).
- `src/style.css`, `src/ui-simplify.css` and `src/App.tsx` have a few enormous lines; add a new CSS or
  component file instead of editing them unless you own them.

## Device-only settings

UI preferences are saved in `localStorage` (`folio-*-vN` keys) and synced between devices through
`/api/ui-presets` (`src/presetSync.ts`). Keys that must stay on one device are never synced: ticker notes,
pinned and muted market items, the concentration limit, recent quick searches and the presets-restored flag.
The list is `PRESET_PRIVATE` in `backend/migrate.py` (the service neither stores nor returns them) and
`PRIVATE_RE` in `src/presetSync.ts`; keep the two in step. Keys that look like secrets or addresses (token, key,
password, session, server, url, origin, host) are also never synced. Add a new device-only key to both lists.

## Line endings

Many source files are CRLF, some LF, one mixed. Edit in place and keep each file's style. `.gitattributes`
pins only the launchers: `*.sh` and `*.command` are LF, `*.cmd` and `*.ps1` are stored LF and checked out as
CRLF. The Claude Code hooks and `pnpm run check:lines` flag whole-file rewrites.

## Working with several agents (`/team`)

`/team <job>` (see `.claude/skills/team/SKILL.md`) splits a large job into 3 to 6 areas with disjoint file
ownership and starts one `implementer` agent per area, each in its own git worktree. The lead merges the
branches, runs the full verify, runs the `data-integrity-reviewer` and `ui-theme-reviewer` agents and adds a
`STATUS.md` entry. Rules for agents: edit only the files you own, prefer new files over shared ones, keep line
endings, commit small and often, do not push, report only what you verified. Worktrees live in
`.claude/worktrees/` (ignored by git); parallel verify runs need their own ports.

The Claude Code hooks (`.claude/settings.json`) block edits to runtime data, databases, `.env*` files and
credentials (`protect-data.mjs`) and report line-ending flips, Python syntax errors and invalid JSON after an
edit (`edit-check.mjs`). They are tested by `tests/hooks.test.mjs`.

## Notifications and desktop builds

- Desktop app: `src/desktopNotifications.ts` picks the runtime (Tauri, the Claude app window, or a browser).
  Tauri's notification plugin always reports "granted" on desktop, so the real switch is the operating system's and
  cannot be read; the Settings panel (`src/NotificationSetup.tsx`) says so and the test result says "handed to the
  system" unless a browser `show` event confirmed it. The Rust commands are `send_test_notification`,
  `desktop_info` and `set_tray_unread` (`src-tauri/src/main.rs`).
- Claude app window: `claude-desktop/folio-claude.js` exposes `window.__FOLIO_CLAUDE_NOTIFY__`, which runs
  `osascript` (macOS) or a PowerShell toast (Windows) through the full-access shell. Exit code 0 means the
  command ran, not that the toast was seen.
- Installers: `node scripts/desktop-preflight.mjs [--monitor]` checks `dist/`, icons, matching versions and the
  staged service before the slow Tauri build. The workflow can be started by hand on any branch (Actions, Run
  workflow). It uses pnpm 10 and Node 22, like `checks.yml` and the lockfile. The macOS app is ad-hoc signed
  (`signingIdentity "-"`) and not notarized; Windows is unsigned. The Windows installer has no bundled monitor on
  purpose (see `START-WINDOWS.md`).

## Releasing

- Claude desktop app: `/desktop-release` (build, bundle check, publish only with Wright's approval).
- Native installers: push a `v*` tag only when Wright says so; `.github/workflows/desktop.yml` builds them.
- Add a dated entry at the top of `STATUS.md` for user-visible changes.
