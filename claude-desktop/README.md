# Folio as a Claude desktop app

Published artifact: https://claude.ai/artifact/41m2EXto7YqXtoCACh8Q7t (slug 18668b88-42b2-4973-97cf-54b50b74af03, capability `desktop`).
Lightweight web/phone version (Alpha Vantage connector): https://claude.ai/artifact/RycjYaDW5cFSUj7TVnH8po

How it works: the real Folio UI runs in a Claude desktop-app window. `folio-claude.js` asks for full access,
finds Python 3.10+, then spawns `bridge.py` (passed with `python -c`), which talks to the Folio service on
127.0.0.1:8766 over stdin/stdout because artifact pages cannot fetch localhost. The bridge starts
`python -m backend.server` when no service is running. `/api/*` fetches are routed through it.

Setup modes (saved in `<base>/claude-app.json`): connect to a running service; **existing folder** (uses that
folder's `data/`); **managed install** (copies backend from the artifact into `<base>/claude-app`, data in
`~/Library/Application Support/Folio` on macOS, `~/Folio-Claude/data` on Windows).

Rebuild and republish: `node claude-desktop/build.mjs` (any OS; `claude-desktop/build.sh` does the same on
macOS/Linux), then publish `claude-desktop/pub` with Claude's artifact `publish_files` (same slug, patch mode).
`.py` files must be served as `.py.txt`.

Both build scripts finish by running `node claude-desktop/check-bundle.mjs`, which fails the build when the
bundle is incomplete or contains something private: the artifact manifest and shell script in `index.html`,
`backend/server.py` and `requirements.txt` in `folio-src/manifest.json` (and a version hash that matches the
bundled files and the working tree), `bridge.py.txt`, dark-theme CSS without `invert()`, no data/database/key/`.env`
files, and a size report against the publish limits. Run it alone with `--json` for machine-readable output.

UI patches for Claude (in `src/main.tsx`, `src/App.tsx`): Market Screen uses `#market-screen` instead of
`?view=screen`; no service worker when `window.__FOLIO_CLAUDE__`.
