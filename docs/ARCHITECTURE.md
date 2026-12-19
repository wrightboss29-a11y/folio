# Folio architecture

This is a map of how the pieces fit, written from the code (December 2026). `STATUS.md` has the history and
the verified behavior of individual features; `AGENTS.md` has the rules for changing things.

## The pieces

| Piece | Where | What it is |
|---|---|---|
| Service | `backend/` | One Python process (standard library only for the core): HTTP API, static file server, background collectors, SQLite storage. Start it with `python -m backend.server --data-dir DIR`. |
| UI | `src/` | React 19 + TypeScript, built by Vite into `dist/`. The service serves `dist/`; in development Vite serves it and proxies `/api` to the service. |
| Desktop shell | `src-tauri/` | Tauri 2 app that shows the same UI in a native window (tray, autostart, native notifications). The packaged Mac app starts the bundled service through `scripts/Open Folio.command`; the Windows app connects to a service you run. |
| Claude app bundle | `claude-desktop/` | The same UI published as a Claude desktop-app artifact. `folio-claude.js` runs a Python bridge so the page can reach the service on `127.0.0.1:8766` (artifact pages cannot fetch localhost). |
| Launchers | `scripts/` | Mac `.command`, Windows `.cmd`/`.ps1`, service and AI-worker start scripts, observation and packaging helpers. |

One service owns one database. Other devices connect to that service over HTTPS (Tailscale serve in the
README); they do not run their own copy.

## Data flow

```
 SEC EDGAR, company RSS/Atom, official calendars,   Alpaca / Massive prices
 Treasury yields, topic feeds, web discovery               |
                 |                                         |
                 v                                         v
        Collector thread "folio-monitor"        Collector thread "folio-market-prices"
        (backend/providers.py)                  (live quotes, intraday and daily bars)
                 |                                         |
                 +-----------------> Store (SQLite, WAL) <-+
                                      backend/store.py
                                            |
        events -> rules -> alerts           |   research_jobs queue
                 |                          |          |
        PushService "folio-push"            |   Research thread "folio-research"
        (Web Push, optional)                |   (backend/research/engine.py)
                 |                          |          |
                 +------ HTTP API  (backend/server.py, /api/*) ------+
                                      |
                              React UI (src/), Tauri window,
                              iPhone home-screen app, Claude bridge
```

1. **Collect.** `Collector.tick()` runs about every 5 seconds and does a small batch each time: due company
   feeds (two per tick), one SEC issuer (when a SEC contact identity is saved), the economic calendar and
   Treasury yields (every 6 hours), and, with a Massive key, hourly company news. Each source targets a
   five-minute interval. Prices run on their own thread so a slow SEC/news cycle cannot delay quotes.
   A first successful poll of a feed or SEC issuer is a quiet baseline: it saves records without alerting.
2. **Store.** Everything lands in `backend/store.py` (`Store.ingest_event`, `save_*`, `source`). SQLite runs in
   WAL mode with foreign keys on. A 403 or 429 from a feed or calendar pauses that source instead of retrying.
3. **Alert.** New events are matched against `rules` (filings, company releases, earnings reminders, macro,
   price/technical thresholds). Matches become rows in `alerts`, deduplicated; read/snooze state is stored
   server-side so every device agrees. `Store.reminders()` creates reminder alerts for calendar events.
4. **Deliver.** The UI re-reads `/api/state` every 15 seconds while the window is visible (and on focus). `PushService` sends Web Push to saved subscriptions when
   `pywebpush` is installed and a `VAPID_SUBJECT` or SEC contact email exists; the Tauri app uses the native
   notification plugin.
5. **Analyze (optional, local).** `Research` queues `research_jobs` for new stories, filings, earnings and
   moves and sends bounded evidence to a local model (`FOLIO_LOCAL_URL`, default Ollama on
   `127.0.0.1:11434`; `FOLIO_LOCAL_ENGINE=llamacpp` for llama.cpp). `backend/research/ai.py` validates every
   output against its source ids and drops trade-call wording. Optional extra nodes must be `https://*.ts.net`
   (`FOLIO_AI_NODES`); `backend/research/worker.py` is the loopback worker such a node runs.
6. **Show.** The UI renders what the API returns. Missing data is shown as empty, never estimated.

`python -m backend.server --no-network` starts the service without any collector (used by the UI audit
and tests); the monitor source then reports "paused".

## Threads in the service

| Thread | Started by | Job |
|---|---|---|
| `folio-monitor` | `Collector.start` | SEC, feeds, calendars, Treasury, Massive daily data and news |
| `folio-market-prices` | `Collector.start` | Live quote and intraday polling (about every 15 s for Alpaca IEX / real-time SIP, once a minute for delayed feeds) |
| `folio-search-*` | `Collector.start` | SearXNG, GDELT and Google News RSS discovery, one thread each |
| `folio-research` | `Research.start` | Report schedules, AI job queue, issuer page checks (also starts the semantic news index) |
| `folio-push` | `PushService.start` | Web Push delivery |
| `folio-local-runtime` | `LocalRuntime.start` | Watches for the configured local model runtime (Windows llama.cpp setup) |

`App.close()` sets each stop event; threads are daemons.

## Storage

One file, `<data-dir>/folio.sqlite3` (default `data/`; Mac installs use `~/Library/Application Support/Folio`).
Beside it: `access-key.txt` (device login key, mode 600), `provider-credentials.json` (provider keys; DPAPI
protected on Windows), `vapid-private.pem` (Web Push key). All of these are runtime data: never edit, copy or
commit them.

Tables, created with `CREATE TABLE IF NOT EXISTS` at startup (`schema_migrations` records the few data
migrations):

| Group | Tables |
|---|---|
| Universe and holdings | `instruments`, `positions`, `instrument_profiles` |
| Prices | `bars` (daily), `live_quotes`, `intraday_bars`, `iex_trade_checks`, `market_benchmark_quotes` |
| Events and alerts | `events`, `event_versions`, `event_article_content`, `event_url_identities`, `alerts`, `rules` |
| Sources | `sources` (health), `feeds`, `feed_polling` (ETag, backoff), `research_feeds`, `research_feed_suppressions` |
| Fundamentals | `financial_facts` |
| Settings and auth | `settings`, `sessions`, `push_subscriptions`, `push_deliveries`, `schema_migrations` |
| Research and AI | `research_config`, `research_jobs`, `research_priority`, `research_evidence`, `research_evidence_versions`, `research_documents`, `report_schedules`, `report_runs`, `report_outbox`, `diary`, `news_reading` |
| Article reading | `publisher_article_reads`, `publisher_article_access`, `issuer_page_checks`, `issuer_page_observations`, `issuer_page_analysis_pending` |
| Discovery and search | `web_discovery_state`, `gdelt_discovery_state`, `google_news_discovery_state`, `web_discovery_leads`, `web_discovery_lead_reviews`, `web_discovery_article_reads`, `discovery_article_auto_state`, `semantic_news_index` |

Schema changes are additive only (AGENTS.md). Back up with `python -m backend.server --backup PATH`.

## Backend modules

| Module | Role |
|---|---|
| `server.py` | `App` (wires store, collector, push, research, local runtime), `Handler` (API and static files), `main()` (`--host`, `--port`, `--data-dir`, `--no-network`, `--backup`) |
| `store.py` | Schema, queries, event ingestion, alert and reminder logic, sessions, backup |
| `providers.py` | `Collector`: SEC, RSS/Atom, issuer calendars, economic calendar, Treasury, Alpaca/Massive prices, error mapping |
| `market_price_feeds.py`, `market_calendar.py`, `event_dates.py` | Price-feed definitions, session calendar, date helpers |
| `indicators.py`, `portfolio_correlation.py`, `market_data_audit.py`, `market_screen_moves.py` | RSI/SMA/ATR and friends, correlation, history audit, movers for the market screen |
| `news_matching.py`, `tracking.py`, `universe.py`, `featured_events.py`, `company_alerts.py` | Ticker/news matching, official feed seeding, seed universe, featured events, focused company alerts |
| `publisher_reader.py`, `issuer_articles.py`, `source_url_identity.py`, `documents.py` | Public article reading (robots-aware), issuer pages, URL identity, uploaded reports |
| `web_discovery.py`, `local_semantic.py` | Background search leads; local semantic/BM25 news index |
| `research/` | `engine.py` (scheduler, jobs, reports), `ai.py` (model calls and validation), `evidence_history.py`, `issuer_monitor.py`, `news_priority.py`, `related_coverage.py`, `report_evidence.py`, `news_connections.py`, `schedules.py`, `worker.py` |
| `rounds.py` | Read-only summaries: allocation, 52-week range, alert stats, market breadth, holdings CSV, daily database snapshots (`daily_backup`, kept 7) and `list_backups` |
| `rounds2.py` | Read-only: watchlist movers by window, week calendar, service diagnostics, backup integrity check (`check_backup`) |
| `rounds3.py` | Read-only: per-symbol returns (1w/1m/3m/1y, only with enough saved history), normalized comparison of 2 to 5 symbols, upcoming events for held names |
| `rounds4.py` | Day change by group and the notes Markdown export |
| `insights.py`, `extras.py`, `migrate.py` | Additive features from saved rows (notes, saved searches, search, alert digest, portfolio value history, watchlist CSV import, source health, freshness, bulk archive, alert cooldowns); capabilities, full export, import dry-run, backup rotation, state ETag; UI presets and import of a JSON export or old database |
| `credentials.py`, `push.py`, `local_runtime.py`, `reflexio_bridge.py`, `insider.py`, `financials.py` | Key storage, Web Push, model runtime, read-only Reflexio bridge (port 8765), Form 4 parsing, SEC facts |

## API

All JSON under `/api/`. Everything except the entries marked open needs a session token (`Authorization:
Bearer`, or the `folio_session` cookie).

- Open: `GET /api/health`; `POST /api/login` (access key) and `POST /api/local-session` (accepted only from
  loopback without forwarding headers, so the local app signs in automatically).
- Read: `/api/state` (instruments, positions, alerts, events, rules, settings, source health),
  `/api/history/<symbol>`, `/api/intraday/<symbol>`, `/api/iex-prices/history`, `/api/financials/<symbol>`,
  `/api/market-screen/{moves,charts,news}`, `/api/market-data/history-audit`, `/api/portfolio/correlation`,
  `/api/research` and `/api/research/*` (jobs, news, coverage, discovery, reports), `/api/integrations/reflexio*`,
  `/api/export`, `/api/export/full`.
- Read, added in rounds 1 to 14 (all GET):
  - Portfolio and market: `/api/portfolio/allocation`, `/api/portfolio/upcoming?days=` (events of held names,
    1 to 90 days), `/api/portfolio/history`, `/api/market/breadth`, `/api/market/session`,
    `/api/watchlist/movers?window=`, `/api/groups/performance`, `/api/calendar/week`.
  - Per symbol: `/api/instruments/<SYM>/range` (52-week range), `/api/instruments/<SYM>/returns`,
    `/api/compare?symbols=A,B&days=` (2 to 5 known symbols), `/api/instruments/archived`,
    `/api/positions/removed`.
  - Alerts and events: `/api/alerts/stats?days=`, `/api/alerts/digest`, `/api/alert-cooldowns`,
    `/api/events/history` (paged), `/api/search`, `/api/saved-searches`, `/api/notes`.
  - Service: `/api/diagnostics`, `/api/health/details`, `/api/capabilities`, `/api/sources/health`,
    `/api/freshness`, `/api/backups`, `/api/backups/<name>/check`, `/api/ui-presets`.
  - Downloads: `/api/export/holdings.csv`, `/api/notes/export.md`.
- Write (POST JSON, bodies capped at 200 kB; 1 MB and 7 MB for research documents and PDFs):
  `/api/instruments`, `/api/positions`, `/api/settings`, `/api/rules`, `/api/events`, `/api/alerts/action`,
  `/api/feeds`, `/api/feeds/discover`, `/api/refresh`, `/api/connections/{market,alpaca}`,
  `/api/push/{subscribe,test}`, `/api/research/*`, `/api/logout`; `DELETE` for removable records.
- Write, added in rounds 1 to 14: `POST /api/notes`, `/api/saved-searches` (at most 50), `/api/alert-cooldowns`,
  `/api/instruments/bulk`, `/api/positions/restore`, `/api/import/{validate,apply,from-database,watchlist-csv}`
  (`validate` is a dry run; apply/from-database take up to 8 MB), `PUT /api/ui-presets`;
  `DELETE /api/saved-searches/<id>` (and rules, feeds, events by id).
- Anything else under `/` is a static file from `dist/` (unknown paths without a dot fall back to
  `index.html`, which makes client-side views work). Responses carry a CSP and `nosniff`/`no-referrer`.
- Binding and origins: `127.0.0.1:8766` by default; cross-origin requests are allowed only for the same host,
  the Tauri origins, Vite dev/preview ports and `FOLIO_ALLOWED_ORIGINS`. Set `STOCK_MONITOR_TOKEN` to replace
  the generated access key.

## UI (`src/`)

`main.tsx` sets the theme from `localStorage` (`folio-theme`, dark by default), registers the service worker
(not in Tauri or the Claude app) and mounts `App`. `App.tsx` holds the top-level views (Overview, Watchlists,
Portfolio, News, Analysis, Events, Alerts, Updates, Technicals, Options Lab, Financials, Reports, Settings)
and loads heavy views lazily. `api.ts` talks to the service (`base` is empty for same-origin, the saved
server for the Tauri app). The market screen is a second entry (`?view=screen`, or `#market-screen` inside Claude).
Panels added in rounds 1 to 14 (each has a `*Logic.ts` twin with the pure parts, covered by `tests/*.test.mjs`;
`panelFormat.ts` holds shared number/date formatting):

| File | Panels (logic file) |
|---|---|
| `InsightPanels.tsx` (`insightsLogic.ts`) | Portfolio allocation, 52-week range, alert activity strip, breadth chip, local backups; lazy-loaded from `App.tsx` via `LazyPanel` |
| `RoundTwoPanels.tsx` (`roundTwoLogic.ts`) | Watchlist movers, week ahead, copy diagnostics, backup check; imported directly |
| `RoundThreePanels.tsx` (`roundThreeLogic.ts`) | Returns, compare, upcoming holding events; lazy |
| `RoundFourPanels.tsx` (`roundFourLogic.ts`) | Groups today, notes export; imported directly |
| `RoundFivePanels.tsx` (`roundFiveLogic.ts`) | Portfolio value history, watchlist CSV import, archived tickers; lazy |
| `RoundSixSearch.tsx` (`roundSixLogic.ts`) | Search, saved searches and ticker notes (`FolioNote`); imported directly |
| `AlertsHealthPanels.tsx` (`alertsHealthLogic.ts`) | Alert digest, alert cooldowns, source health and freshness; lazy |
| `HistoryPanels.tsx` (`historyPanelsLogic.ts`) | Removed holdings (restore) and event history; lazy |
| `ServiceStatusPanels.tsx` (`serviceStatusLogic.ts`) | Market-session chip, service capabilities; imported directly |
| `SinceLastVisit.tsx` (`sinceLastVisitLogic.ts`) | "Since your last visit" summary; imported directly |

Pure logic lives in plain `.ts` modules (`calendar.ts`, `alertFilters.ts`, `optionsAnalytics.ts`, ...) so
`tests/*.test.mjs` can import them with `node --experimental-strip-types`.

Styles: `style.css` plus one CSS file per feature, written for light mode. `scripts/dark-theme.mjs` is a
PostCSS plugin (registered in `vite.config.ts`) that appends an `html[data-theme="dark"]` twin of every rule
that sets a color. See `docs/DEVELOPMENT.md` for the rules.

## Build outputs

| Command | Output |
|---|---|
| `pnpm build` | `dist/` (served by the service and bundled by Tauri) |
| `pnpm desktop:build` | Installers under `src-tauri/target/` (`.app`/`.dmg` on macOS, NSIS `.exe` on Windows); CI does this on `v*` tags (`.github/workflows/desktop.yml`) |
| `node claude-desktop/build.mjs` | `claude-desktop/pub/`: `index.html`, `assets/`, `folio-claude/` (shell + `bridge.py.txt`) and `folio-src/` (the backend as `.py.txt` plus `manifest.json` with a content-hash version), checked by `claude-desktop/check-bundle.mjs` |
| `python scripts/package_folio_mac.py --portable-zip PATH` | Portable Mac zip (after `pnpm build`) |
