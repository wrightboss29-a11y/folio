# Folio on this Windows PC

## Install the Windows desktop app (installer)

The installer comes from the **Build desktop installers** run on GitHub (Actions, then the
`folio-windows-latest` artifact, a `.exe`). It is **not code-signed**.

1. Run the `.exe`. Windows SmartScreen says "Windows protected your PC": press **More info**, then **Run anyway**.
   It installs for your user only and needs no administrator rights. It installs Microsoft WebView2 if missing.
2. The installed app carries the Folio service and starts it with the guarded Windows launcher, using the **Python it carries**
   (you do not need to install Python; the portable zip still needs it). Its data lives in
   `%LOCALAPPDATA%\com.wright.folio` and starts empty: use **Settings > Data & privacy > Move your data**
   to bring in tickers, holdings, rules and presets from your old Folio, then enter your Alpaca keys under
   **Settings > Market data**. If your own launcher's monitor is already running and healthy, the app reuses it and your
   saved data as before (see Local port selection below).
3. Notifications: in Folio open **Settings > Desktop notifications**, press **Turn on desktop notifications**,
   then **Send test notification**. Notifications show as "Folio" only for the installed app (a copy run from a
   build folder shows as Windows PowerShell). If nothing appears, open **Settings > System > Notifications**, turn
   on **Folio**, and check **Focus** (Do Not Disturb, called Focus assist on older Windows). The test says only
   that the notification was handed to Windows, because Windows does not let an app confirm it was seen.
4. The tray icon shows the unread alert count in its tooltip. App crashes are logged in
   `%LOCALAPPDATA%\com.wright.folio\logs`.

Not tested on a real Windows PC in this repository's checks: the installer, SmartScreen steps and toast delivery.


## Local port selection

The guarded Windows launcher first reuses a healthy Folio service if it finds one. When it needs to start Folio, it checks ports 8766, 8767, 8768, and 18766 in that order and uses the first available one. This handles Windows-reserved ports without stopping an unknown service. The backend serves the production dashboard and API from the selected local address; use the reported address when opening Folio or configuring private device access. If none of those ports is available, the launcher stops without starting another monitor.

## Native Windows desktop app

The Tauri Windows bundle now includes Folio's Python backend, production frontend, and guarded Windows launcher as resources. Opening the desktop app starts or reuses the local monitor without opening a separate browser, checks the monitor's actual local port, and uses that address in every app window. The monitor's per-user data is kept under Tauri's Windows local-app-data folder rather than beside the installed resources. If a healthy source-install monitor is already running, Folio reuses it and leaves its database in place; Folio does not copy or migrate the source `data` folder.

The app still opens if the external model drive is unavailable; the dashboard and source monitor run while local AI reports its own unavailable/paused state. Python 3.11 or newer is required. Building a native installer also requires Rust's stable MSVC toolchain, Microsoft's C++ Build Tools with **Desktop development with C++**, and WebView2. See the official [Tauri Windows prerequisites](https://v2.tauri.app/start/prerequisites/) and [resource bundling guide](https://v2.tauri.app/develop/resources/). Use `pnpm desktop:build --bundles nsis` from the source checkout to create the Windows installer.

# Latest reader update — November 22, 2026

The article reader can now refresh a saved public-page capture even when it did not hit Folio's length limit. It keeps the current copy if a publisher blocks a refresh. The API now reports its loaded article-reader version, and the guarded launcher compares that with the installed version. An older service gets a local update-needed notice; the launcher does not restart an unidentified process. The reader, cache, and health checks passed 51 focused tests; the production TypeScript/Vite build passed. The existing service was not restarted: this session cannot identify its owner safely. See [STATUS.md](STATUS.md) for the verified activation state.

> **Latest build check — November 21, 2026, 4:59 PM ET:** The company detail panel now keeps optional technical readings collapsed and loads the sampled IEX history only when opened. TypeScript and Vite builds passed (1,699 modules); the combined pnpm command hit a Windows workspace-path `EPERM`, and no packages were installed. The Mac source archive includes this build. The saved Windows model path remains on D:, with its 1 GiB free-space floor and 5 GiB memory gate. C: has 7.89 GiB free; D: has 1.06 GiB. This pass could not reach the local API/preview, so check Folio from the existing Desktop shortcut and do not start a second monitor. The Mac archive is source, not a native `.app`/`.dmg`.

> **Latest build and saved-state check — November 20, 2026:** The production build now includes IEX trade-interval context: same-check SPY/QQQ/SMH comparisons, eligible saved-group peers, time-matched linked stories, and an optional citation-checked local-AI review. It needs an Alpaca connection and two distinct saved trades before showing a move. TypeScript/Vite build passed (1,699 modules) and changed Python files compile; no tests were run. The read-only DB passes `quick_check` and has 81 watching, 2 sold, 3 unverified instruments, 869 discovery leads, and 811 ready / 32 queued / 25 error research jobs. The saved-lead reader migration is present. No Alpaca keys or quote rows are saved. Saved source status: Fed press releases and Google News RSS are `ok`; SearXNG is unavailable; GDELT is timing out on its saved schedule; both BLS sources remain paused after Folio received 403. TinyFish read the official [BLS CPI RSS](https://www.bls.gov/feed/cpi.rss) and [BLS calendar ICS](https://www.bls.gov/schedule/news_release/bls.ics), but Folio's fetch path is not verified; do not resume or bypass its pause. This session could not reach the local API/preview or visually inspect the app, so the new backend is not claimed as active in the running monitor. Use the existing **Folio Market Desk** shortcut; do not start another service. C: has about 9.17 GiB free and D: about 1.06 GiB, above the 1 GiB floor.

> **Earlier live check — November 19, 2026, 10:50 PM ET (November 20, 03:50 UTC):** At 10:44 PM ET, Folio API 0.3.0 and the frontend preview returned HTTP 200; the preview JavaScript matched the newly built bundle. At 10:50 PM ET, read-only SQLite `quick_check` returned `ok` with 793 ready and 25 error analysis jobs. At 10:50 PM ET, the scheduled SearXNG and Google News RSS rows still show eight candidates each and zero failures; next checks are due around 11:02 PM ET. GDELT remains at ten failures, zero candidates, and its saved retry at 1:51 AM ET. Broad Google News feeds remain paused after HTTP 429. The authenticated state last showed 86 instruments, no saved price keys, and local AI ready. Both reader migration tables remain absent; Windows denies process-owner checks, so no restart was attempted. The new collapsed price setup is live in the preview, with the served JS matching the build. Screen inspection remains unavailable. C: has 1.16 GiB free (about 167 MiB above the 1 GiB floor); D: has 1.06 GiB free (about 65 MiB above the floor).

> **Storage maintenance — November 19, 2026:** Fifty-one snapshots (1,153,196,032 bytes; about 1,099.8 MiB) are preserved at `D:\research_data_lake\FolioBackups` with a verified SHA-256 manifest. The latest old snapshot was copied and checked before its C: source was removed. C: has 1.16 GiB free (about 167 MiB above the 1 GiB floor); D: has 1.06 GiB free (about 65 MiB above the floor). Avoid downloads and large writes while D: is this close to its floor.

> **Local AI check — November 19, 2026:** The configured Llama 3.2 3B model file exists on D: and matches its saved size. The guarded model-only launcher now verifies that port 1235 can be bound before starting llama.cpp. It correctly did not start a duplicate; the live `/v1/models` endpoint confirms `llama3.2:3b` is already serving. The latest completed analysis in the saved database used that model and cited its source evidence.

> **Earlier startup check — November 19, 2026:** D: was mounted and the configured Llama model was present. The guarded monitor launcher did not start a second service. Its backup passed `quick_check`. The source build was not confirmed loaded in the open dashboard.

> **Earlier post-build check — November 19, 2026:** C: had 1.23 GiB free and D: 2.14 GiB. Shell HTTP probes did not reach the local service ports, even as monitor, SEC, feed, and local-AI records continued updating in the database. The port owner cannot be identified, so do not start another monitor. Current free-space readings are in the storage maintenance note above.

## Open Folio

Folio uses one local monitor and the existing database at data/folio.sqlite3. Its documented monitor address is http://127.0.0.1:8766/. If the browser is closed, double-click [scripts/Open-Folio-Windows.cmd](scripts/Open-Folio-Windows.cmd) or use the Folio Market Desk shortcut. The launcher checks the existing service and reuses it; it stops if the expected health check fails rather than starting a second database. It also checks whether that service has loaded the current News reader and writes a local update-needed notice when it has not. It opens your last saved view; a fresh install starts at Overview. The monitor is configured to start at Windows sign-in. To remove that startup task, use [scripts/Remove-Folio-Windows-AutoStart.cmd](scripts/Remove-Folio-Windows-AutoStart.cmd); this leaves Folio data intact. The Mac source launcher is [scripts/Open Folio.command](scripts/Open%20Folio.command); it stores new Mac data under `~/Library/Application Support/Folio` and does not depend on D:. A native Mac installer still needs a macOS build host.

## Daily use

Use the **Search** button at the top of Folio, or press **Ctrl+K**, to find tracked companies or open a section. Search accepts tickers, company names and saved groups; select a company to open its details.

In **Watchlists**, use Screen and Sort by to organize the list, then **Export shown CSV** to download the selected rows. Price and RSI screens need saved price data and can contain stale readings.

1. Start with **Overview** for current alerts and source health. **Refresh sources** requests a full source refresh; respect existing backoff and pause messages.
2. Open **Analysis → News Pulse** to filter saved news by company, group, topic, source, event wording and AI-review status. Open the original source to confirm context and publication date.
3. Treat web-search previews as leads until you open and check the publisher. Related saved coverage is a comparison aid, not confirmation.
4. In AI summaries, check the source ledger, excerpt scope, uncertainty and missing coverage. AI-generated implications are not source facts.
5. Use **Alerts** to review unread items with filters; avoid bulk mark-as-read. Events, Financials, Watchlists, Portfolio, Technicals, Options Lab, News, Reports and Settings are available from the main navigation.
6. Use Overview's price chart and **Analysis → Price comparison** when saved daily or intraday price history is connected. The chart supports candles/line, ranges, volume, and moving-average overlays.

7. On a company detail with saved IEX history, use **Trade interval review** for same-window market/group comparisons and linked stories. It needs two distinct IEX trades. AI output is tied to saved evidence and labels inference; this context cannot establish cause.

## Current service state and limits

- The last Windows startup check found 1.2 GiB available RAM and safely left the Llama model stopped below the 5 GiB threshold. Earlier live AI and news numbers below are historical; the current source build is not confirmed loaded in the open dashboard.
- The Analysis build has a collapsed source section per failed review. When the old API omits `saved_sources`, the frontend first checks for a saved report run whose `analysis_job` exactly matches the failed review, then shows up to 24 validated, deduplicated HTTPS links from that run's evidence and comparison evidence. If none are available, it uses an exact `story_evidence_id` match from current news or market evidence. In the latest live queue, two of the first five failures showed exact story links and **Notable stock alerts** showed 24 report links; two had no safe source links. These fallbacks may not include every review input. Full source metadata still needs activation in the existing backend.
- The last recorded live source panel showed 65/65 mapped SEC issuers checked recently. Publisher coverage needed MASSIVE_API_KEY. Treat those counts as a prior snapshot until the running API is safely verified.
- An earlier November 19 source snapshot showed SearXNG and Google News RSS healthy. Use the latest source status at the top of this guide; preserve all pause/backoff behavior. A public check returned HTTP 429 for a generic GDELT request; preserve its schedule. Some older source-panel counts are historical. Preserve all pause/backoff behavior; do not retry early or bypass access restrictions.
- Price-action chart and peer-comparison screens are integrated, but the market-data provider is not configured. Price paths, peer returns, and price-based technical readings stay blank until saved price history is available. There is no broker login or order execution.
- Docker Desktop was not running in the desktop inventory during this pass. Its Linux engine and containers were not inspected. Use Docker Desktop's Troubleshoot UI for diagnosis; do not reset, prune, reinstall or delete volumes.
- The November 19 startup check measured C: at about 1.98 GiB free and D: at about 2.14 GiB, above the 1 GiB floors. Available RAM was 1.2 GiB. Keep both drives above 1 GiB and confirm at least 5 GiB available RAM before starting an unloaded model. Folio uses the configured model file on D: and does not copy weights to C:.
- Automatic delivery to a chat and shared phone access are not connected. Keep this PC awake and online for scheduled source checks.

## Privacy and troubleshooting

The local database, access key, model configuration and service logs are under data/. Do not share or publish that folder. The monitor and AI endpoints are bound to loopback. Source feeds receive only the information needed for their requests; web discovery queries contain public tickers, company names or topics. Provider keys and brokerage data are not needed for the currently working saved-news and filings workflow.

For monitor startup or source errors, see this checkout's `data/service-error.log`. For local AI startup errors, see `data/ai-error.log` and the visible AI pause reason in Folio. Keep the existing data directory and monitor. The last database backup for the source-reader rollout passed `quick_check`, but the active listener's actual database path has not been confirmed; do not assume the backup matches it. Before any backend restart, identify the process and database path, then back up that database. Windows blocked the process query and the control helper could not read elevated Task Manager or Services. Do not lower Windows security or run a second monitor; use a readable standard-user process view or provide the PID and executable/script path first.

Prices remain disconnected until an Alpaca key pair is entered privately. Folio's existing Alpaca snapshot collector is the semi-live price source; no separate collector or brokerage order access is needed.

## Semi-live price setup — November 16, 2026

Folio already includes an authenticated Alpaca snapshot collector that batches all active confirmed symbols about every 15 seconds. The free Basic plan supplies real-time IEX data from one exchange, so it is the practical starting option for semi-live prices across the full watchlist. Every market-data API requires a key. To connect it, sign in/create an Alpaca account, generate the paper-account API key pair, then enter both values privately in Folio → Settings → Market data. Choose **Real-time IEX** first. Folio only reads market data; it does not place orders. Never send the secret through chat.

Current runtime check: no keys, 0/81 fresh intraday snapshots, 0/81 daily histories, no successful quote check. The app's source now correctly preserves the selected consolidated SIP feed label, but the running monitor has not been safely updated. Its restart is deferred until the existing process and database path are verified. The updated build passed; no tests were run, no quote endpoint was called, and no service/database was changed.

Official references: [Alpaca plans and authentication](https://docs.alpaca.markets/us/docs/about-market-data-api) · [Alpaca data feeds](https://docs.alpaca.markets/us/v1.4.2/docs/real-time-stock-pricing-data).

## Latest check — November 16, 2026

The saved Folio screen is Settings → Market data. No Alpaca keys are saved; IEX is selected; coverage is 0/81 fresh snapshots and 0/81 daily bars. To get semi-live prices, enter an Alpaca Paper Only key pair privately and start with IEX; Folio batches the watchlist about every 15 seconds and does not place orders. Paper Only keys do not provide delayed SIP.

The saved database passed a read-only `quick_check` and shows 643 ready AI reviews and 25 failures. The updated project build explains old generic failure records more accurately, but its display has not been verified in the running page. No reviews, alerts, service, or database were changed. Google News RSS is healthy; SearXNG/GDELT have saved retries. C: has about 8.22 GiB free; D: is not mounted. Docker Desktop is not open, and process/port identity could not be inspected safely. Keep using the guarded Folio launcher and do not start a second monitor.

## Pricing collector note — November 16, 2026

The Alpaca collector's source-status message is fixed so it can finish normally after storing a successful batch. The code now reports full or partial coverage without treating the message text as a callable expression. The source tests were read, not run. No Alpaca key or price request was used. The current UI remains at 0/81 and no service or database state changed.


## Current price choices in the source build — November 16, 2026

Folio's source includes free live IEX snapshots (one exchange, about every 15 seconds), broad consolidated SIP one-minute bars delayed by at least 16 minutes for accounts with SIP-history access, and paid real-time SIP snapshots. Alpaca's documentation says historical requests ending at least 15 minutes ago do not require the paid real-time plan, but Paper Only accounts are entitled to IEX only. Folio labels each quote by its feed and provider timestamp.

The runtime still has no saved Alpaca credentials and 0/81 current quotes. To enable prices, create/sign in to Alpaca, generate paper API keys, and enter them privately under Settings → Market data. The production build and backend syntax/import checks passed. No quote was requested and no tests were run. Do not restart the current service until its process/database path is verified.

Official references: [Alpaca market-data plans](https://docs.alpaca.markets/us/docs/about-market-data-api) · [SIP historical access rules](https://docs.alpaca.markets/us/docs/market-data-faq) · [historical bars API](https://docs.alpaca.markets/us/reference/stockbars).

## Semi-live price setup and activation state — November 16, 2026

For free live prices, create/sign in to an Alpaca Paper Only account, enter its API keys privately in Folio → Settings → Market data, and choose IEX. It covers one exchange and Folio checks all confirmed symbols about every 15 seconds. Delayed SIP is an optional broader route only for accounts with SIP-history access; Paper Only accounts cannot use SIP. Full real-time SIP requires an eligible paid subscription. All routes require API keys; Folio does not place orders.

Do not start a second monitor while port 8766 is occupied by a service that fails Folio health checks. The guarded launcher refused the start, and current Windows permissions prevent identifying the listener or its DB path. The existing saved DB passed `quick_check`; a private verified backup is in `data/folio-before-safe-start-20261116-0657.sqlite3`. D: is currently unavailable. Preserve the existing process until its identity and database are confirmed.

## Additional official news feeds — November 16, 2026

The source now seeds NIST Electronics, Information Technology, Cybersecurity, Standards, and Cybersecurity Insights RSS feeds in the existing topic-feed registry. NIST's [RSS directory](https://www.nist.gov/coo/nist-rss-feeds) lists the URLs. The project's saved database already has Electronics and Information Technology enabled under custom labels; the startup seeder preserves them and adds the three missing feeds unless the user removes them. Feed checks continue through the existing bounded collector with its per-source backoff. These topic mentions do not create alerts. The running service has not safely loaded this seeder yet; resolve the port 8766 owner and matching database before restarting it.

## Price data setup correction — November 16, 2026

The price selector now includes Massive Stocks Starter snapshots: all-market U.S. stock coverage delayed by 15 minutes, using the existing Massive key and one batched request about every minute. Massive's current Starter price is $29/month; the free Basic plan is end-of-day only. Alpaca Paper Only keys provide live IEX only. Accounts with SIP-history access may request historical consolidated SIP bars older than 15 minutes; Folio requests them at least 16 minutes late. Real-time SIP is a paid plan. A 403 from Alpaca historical SIP now triggers an IEX daily-history fallback.

The production build succeeded (1,676 modules), and Python syntax parsing passed. No tests were run. No account/key was entered, and no provider request or paid subscription was made. The open runtime has not been restarted: port 8766 is occupied by an unidentified service that fails Folio health checks. See [Massive snapshots](https://massive.com/docs/rest/stocks/snapshots/full-market-snapshot), [Massive pricing](https://massive.com/pricing), [Alpaca plans](https://docs.alpaca.markets/us/docs/about-market-data-api), and [Alpaca paper-account limits](https://docs.alpaca.markets/us/docs/paper-trading).

## Turn on the existing live IEX price feed — November 16, 2026

Folio already has a free semi-live price option: Alpaca Basic real-time IEX snapshots, batched across confirmed tickers about every 15 seconds. It is live data from one exchange and feeds Folio's existing price screens and rules. To connect it, create/sign in to an Alpaca account, create paper-account API keys, then enter the key ID and secret only in Folio → Settings → Market data. Do not paste them into chat. After saving, confirm the source health message and provider timestamps before relying on price-based views.

The active service currently reports no saved Alpaca/Massive key, IEX selected, 0/81 fresh quotes, and 0/81 daily bars. Its `/api/health` is healthy, but the process and database location are still not verified, so do not replace/restart it. The latest source build includes extra paid/delayed options that are not yet confirmed in the running app. The side build's two-hour IEX worker is redundant with Folio's existing faster batch and should not be launched separately.

## Price connection rechecked — November 16, 2026

The visible Market data screen now confirms the current monitor exposes IEX, delayed SIP, Massive delayed snapshots, and live SIP. It still has no saved provider key and no quote history. Start with the existing free Alpaca IEX batch; after entering a paper-account key pair in Folio, verify source health and a provider timestamp. This check did not enter credentials, request quotes, or change a provider setting.
## Latest work — November 16, 2026

Saved-price charts on Overview and company detail now offer a collapsed, date-windowed list of saved news, issuer updates, SEC filings, and dated earnings for the selected ticker. Links are HTTPS-only, and the section states that a ticker mention and timing do not prove company exposure or explain a price move. It uses existing saved records and adds no network source.

The existing Folio browser page is open on Market data: IEX is selected, but no provider key is saved and there are 0/81 fresh quotes or daily histories. Enter Alpaca keys only in the app when ready. Current C: free space is 7.65 GiB; D: is unavailable, and Docker's Linux engine pipe is missing. Do not restart the occupied/unknown Folio runtime or modify its database until the listening process and database path are verified. Production build passed; no tests were run.


## Active review source links — November 16, 2026

Queued and running reviews now include a collapsed, bounded source-link inspector matching the failed-review view. It returns validated public HTTPS source metadata only; prompts and source excerpts are not exposed. Older or empty monitor responses can fall back to exact report-job or story-evidence matches, labeled as partial. Frontend production build and backend Python AST parsing passed; no tests were run. The running monitor was not restarted, and no review or database state was changed; activate this source update only after confirming the existing service and database identity.

Runtime recheck after the source update: no Folio listener or `/api/health` response was available on ports 4173, 8765, or 8766. C: has 7.65 GiB free; D: is not mounted. The new source/build is therefore not active in a running monitor. No service, model, or database was started, stopped, or changed.

## Offline related-coverage fallback — November 16, 2026

When LM Studio embeddings or Qdrant are unavailable/paused, Folio now falls back to an in-memory BM25 ranking of up to 160 already-saved news records. It returns at most six validated public HTTPS links and shows shared terms; it does not fetch pages, add a database index, or send text externally. Copy labels these as keyword retrieval cues only, not semantic matches or evidence of a shared event. Existing local embeddings/Qdrant remain the primary method when available. `npm run build` and Python AST parsing passed; no tests were added or run. No provider, model, package, service, or database was changed.

Runtime check after this build: C: has 7.75 GiB free; D: is not mounted. No listener was found on local ports 4173, 8765, or 8766, and the latest built source is not active in Folio. The local semantic module imports successfully. No monitor or AI service was started.

## News discovery coverage update — November 16, 2026

The existing SearXNG, GDELT, and Google News RSS background collectors now use offset positions in their shared ticker/theme rotation, reducing repetitive same-target checks while keeping each provider's 15-minute schedule and its own persisted retry/backoff. Manual searches also use the existing Google News RSS fallback when SearXNG returns no eligible public links; HTTP 403/429 still stop fallback. Results remain unverified discovery leads: no article pages, saved news, alerts, or AI reviews are created by background search. No new provider, external package, or endpoint was added. Python syntax/import checks passed; no tests were added or run. No service or database was changed.

## Background-search shutdown guard — November 16, 2026

The existing collector now checks its stop signal between SearXNG, GDELT, and Google News RSS polls, so it will not begin another search after shutdown is requested. A request already in progress still waits for its configured timeout. Python syntax and module-import checks passed; no tests were added or run. No listener was found on ports 4173, 8765, or 8766; C: has 7.74 GiB free and D: is not mounted. No monitor or database was started or changed.

## Free consolidated price route — November 16, 2026

The existing Alpaca connector can provide full-market historical SIP bars with roughly 16 minutes of delay for accounts with SIP-history access. Alpaca's [official market-data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq) says requests ending at least 15 minutes ago do not require the paid real-time subscription; [Paper Only accounts](https://docs.alpaca.markets/us/docs/paper-trading) are limited to IEX. The other free option is live IEX snapshots, about every 15 seconds, from one exchange. Full real-time consolidated SIP remains paid. The price selector and analysis guidance now explain these choices accurately. npm run build passed; no tests were run.

To activate prices, create/sign in to a free Alpaca account, generate API keys, and enter them only in Folio Settings → Market data. No account or keys were created here. Windows currently does not see D: and no Folio listener is available on the expected local ports, so no quote has been verified and this source update is not active in a running monitor. Do not start a second service or model while that remains unresolved. No external code or package was added; I checked Alpaca's official API docs and reused Folio's existing provider and history endpoint.

## Price setup recommendation and side-build merge — November 16, 2026

Folio already has the suitable low-cost route for semi-live prices. Start with free Alpaca live IEX: Folio batches confirmed symbols about every 15 seconds, though IEX covers one exchange and can be quieter. Broad delayed SIP is an optional route for accounts with SIP-history access; Paper Only accounts are IEX-only. Current Alpaca docs allow eligible accounts to request historical SIP bars once the requested end time is at least 15 minutes old. Live consolidated SIP is paid. No user account or API key was created; prices remain unverified until the user enters keys in Folio Settings → Market data.

I reviewed Twelve Data's official Basic tier as a no-brokerage alternative. Its current pricing lists 8 API credits/minute and 800/day; its credit examples charge by symbol, and Basic WebSocket testing is limited to eight simultaneous trial symbols. That makes it a poor fit for repeated full-watchlist refreshes, so no additional provider or package was added. The side-build's background IEX collector was not duplicated because the main Folio collector already polls the same source more frequently and stores feed-tagged quotes/bars.

The useful side-build story-reader flow is integrated: a saved public HTTPS article can open in a dedicated Folio desktop window; Folio's saved excerpt/AI review stays in the main app, the original browser link remains available, and the new window does not receive the main-window app capabilities. No article is fetched or analyzed just by opening it. Tauri's official v2 capability documentation was checked; the window-creation permission is scoped to `main` only.

`npm run build` passed (1,685 modules); the Tauri capability file parsed and its window scope was checked. Side-build tests were read to preserve the expected safe-link and excerpt behavior; no test suite was run. No provider call, account signup, service restart, database change, or live-window visual check occurred. At the last runtime check D: was absent and no Folio listener was available, so these source changes are not confirmed active in a running app.

References: [Alpaca plans](https://docs.alpaca.markets/us/docs/about-market-data-api) · [Alpaca historical SIP access](https://docs.alpaca.markets/us/docs/market-data-faq) · [Twelve Data pricing and credits](https://twelvedata.com/pricing) · [Twelve Data WebSocket limits](https://twelvedata.com/docs/websocket/websocket-getting-started) · [Tauri v2 capabilities](https://v2.tauri.app/security/capabilities/) · [Tauri v2 WebviewWindow](https://v2.tauri.app/reference/javascript/api/namespacewebviewwindow/).


## Market reference context — November 16, 2026

Analysis → Daily moves now includes timestamped SPY, QQQ and SMH reference returns and optional per-mover comparisons. Folio adds those symbols to its existing selected-feed batch and stores their latest observations separately from the tracked-company table, so they do not become holdings or trigger company alerts. The comparisons require a fresh quote from the same feed and local market date, and note that provider trade timestamps can differ. The panel will remain in its waiting state until price keys are saved and a provider check succeeds.

For the free IEX route, Folio uses one multi-symbol snapshot request about every 15 seconds. This fits the full confirmed watchlist plus the three references; Alpaca's Basic live WebSocket is capped at 30 symbols, so switching to that stream would leave much of this watchlist uncovered. Alpaca's official [plan limits](https://docs.alpaca.markets/us/docs/about-market-data-api) and [multi-symbol snapshot API](https://docs.alpaca.markets/us/reference/stocksnapshots-1) support this choice.

The implementation adapts the supplied side build's market-context behavior to Folio's current Alpaca/Massive snapshot paths; no second poller or external package was added. Alpaca's official [multi-symbol snapshot documentation](https://docs.alpaca.markets/us/reference/stocksnapshots-1) confirms that one request can return latest-trade and previous-daily-bar data for multiple symbols. The production frontend build passed (1,688 modules); Python syntax parsing passed. Existing relevant test sources were read, no tests were added or run, and no quote request was made. The Windows monitor is not running in the current workspace (no listener on 4173/8765/8766) and D: is unavailable, so live display remains unverified.

## General topic-feed revisions — November 16, 2026

The latest source build keeps prior excerpts for general RSS topic feeds. News Pulse can show the bounded revision history; AI review state is tied to the content revision, and a new report can compare a correction with the earlier excerpt. Metadata-only retimestamps do not count as new story activity. The backend/schema/API change is not verified in the running monitor and should be activated only through the guarded startup after confirming the process and database.

Production frontend build and Python syntax compilation passed. No tests were run, and no service or database was changed. Semi-live prices already use the existing Alpaca batch: free live IEX about every 15 seconds, with delayed and paid options also visible in Settings. The current screen has no keys and 0/81 prices; enter any key pair only in the app and verify its source health/timestamps before using price alerts.

## Discovery archive update — November 16, 2026

The source build now retains up to 25,000 unverified search leads for 90 days and pages through older records in groups of at most 500. Search stays local to the leads loaded in Folio; loading a page does not send a search query. The database was checked read-only and remains unchanged. Do not activate the new backend by starting a second monitor: the current browser is open, but the shell could not identify its listener owner. Use the guarded startup path only after confirming the existing process and data folder.

## Latest startup setup — November 19, 2026, 11:19 PM ET

The existing guarded Folio launcher is now set to run at this Windows account's sign-in through a per-user Startup shortcut. It reuses the healthy monitor and AI model, checks the D: model and the saved 1 GiB disk floor, and opens no browser during sign-in. Use the **Folio Market Desk** shortcut on the Windows desktop or double-click `scripts/Open-Folio-Windows.cmd` to open Folio in its app-style window. Both open the same guarded launcher and use the configured local model on D:. The current Mac source package is `../Folio-Mac-source.zip`; see [START-MAC.md](START-MAC.md). It stores new Mac data on the Mac and does not depend on D:. Native `.app`/`.dmg` and NSIS installers are still not built.

## Runtime check — November 21, 2026

The current local API, browser preview, and D:-hosted local AI are responding. A fresh installation opens Overview; this user's saved page preference remains honored. The app currently has 81 active tracked instruments and 224 unread alerts. No market-data key or prices are present, so price alerts and sampled IEX comparisons remain waiting for a provider connection. D: has 1.06 GiB free, only slightly above its 1 GiB reserve; keep it connected and avoid container installs for now.


## Latest Windows launch and service check — November 21, 2026, 4:30 PM ET

Company detail now has a **Read full story** action for each of its five newest saved stories. It reuses Folio's saved-article reader: opening it shows the stored excerpt, while publisher-text retrieval and local-AI review each require a separate click. Existing source safety and evidence handling remain in place. Browser inspection confirmed the live Watchlists → NVDA → story → reader path.

API health and preview returned HTTP 200; the preview JavaScript (`assets/index-z79_TRa_.js`) matches the production `dist`. The model endpoint lists `llama3.2:3b`. SQLite `quick_check=ok`; saved state: 81 watching, 2 sold, 3 unverified instruments; 271 alerts (224 unread in Overview); 438 source rows; 865 ready and 26 error research jobs. Overview shows 22 active rules and 14 fresh issuer feeds. Prices remain unconnected.

Source rows: 387 ok, 4 partial, 3 error, 23 paused, 18 resolved, 3 setup. SearXNG and Qdrant are unavailable. Existing retry/backoff and 403/429 pauses remain intact. C: has 7.90 GiB free and D: 1.06 GiB, above the 1 GiB floor but with little room. No monitor restart or database write was made.

Refreshed the D:-independent Mac source archive: 255 files, 1,109,870 bytes, ZIP CRC clean, current source and UI included, no private database, credentials, or model weights. It is runnable source, not a signed/native `.app` or `.dmg`; a Mac host is required for that build. Windows still uses the existing Folio Market Desk shortcut and guarded D:-model launcher. No tests or new package installs were run. Keep the same active Folio goal.


## News relevance and concise company profiles — November 21, 2026, 4:39 PM ET

Refined the company profile news area after the live NVDA view showed broad publisher stories next to company-specific coverage merely because an excerpt mentioned Nvidia. The profile now keeps configured company-feed items and publisher stories whose headline names the tracked company in the main five-item list. Stories linked only from their saved excerpt are under a collapsed **Excerpt-only mentions** disclosure, which tells the user to check the source before treating the item as company-specific. These stories remain in News and the full archive. Title matching reuses Folio's existing conservative tracked-mention utility; there is no new endpoint, provider, database write, or package.

Profile summaries now show at most 320 characters with **Read full saved excerpt** for the complete stored text. Story-reader opening, publisher fetch, and local-AI review remain separate steps. The main headline/context grouping was verified in the live NVDA profile, including an Amazon Decart story appearing under excerpt-only mentions. The latest preview bundle was also checked directly: API 0.3.0 and preview returned HTTP 200, served asset returned HTTP 200, and the served JS hash matches the production build. TypeScript/Vite production build passed (1,699 modules). No tests were run.

Read-only DB `quick_check=ok`; 81 watching, 2 sold, 3 unverified instruments; 271 alerts; 439 source rows; 865 ready and 26 error research jobs. Source statuses: 388 ok, 4 partial, 3 error, 23 paused, 18 resolved, 3 setup. SearXNG and Qdrant are unavailable; retain scheduled retries and all 403/429 pauses. C: has 7.90 GiB free, D: 1.06 GiB, above the 1 GiB floor but with little headroom. No service restart occurred.

Refreshed the D:-independent Mac source archive: 255 files, 1,111,005 bytes, ZIP CRC clean, latest `dist` included, and private database/model files excluded. It remains source rather than a native signed Mac installer. Windows remains on the existing guarded Folio desktop launcher and D:-configured model. The original Folio goal remains active; do not create a new goal.


## Final preview and package verification — November 21, 2026, 4:45 PM ET

The final TypeScript/Vite build passed (1,699 modules). Folio API health returned HTTP 200 (version 0.3.0); preview and its new JavaScript bundle both returned HTTP 200, and the served asset name matches the production `dist`. The model API lists `llama3.2:3b`. A browser tab left open during the build may need one refresh to load the latest company-news grouping and shorter excerpt previews.

Read-only database integrity remains `ok`: 81 watching, 2 sold, 3 unverified instruments; 271 alerts (224 unread); 439 sources; 865 ready and 26 error research jobs. Current source statuses: 387 ok, 4 partial, 4 error, 23 paused, 18 resolved, 3 setup. SearXNG and Qdrant remain unavailable. C: has 7.89 GiB free; D: 1.06 GiB. Keep all retry/backoff and HTTP 403/429 pauses; do not start containers while D: is near its floor.

The current D:-independent Mac source ZIP contains 255 files (1,111,005 bytes), passes CRC validation, includes the latest production bundle, and excludes private database and model files. It is source rather than a native Mac installer. No service restart, database write, test run, or new dependency occurred.

## News article reading — November 22, 2026

In News, click **Read article** to open one story and load the text its public publisher page exposes. The reader labels publisher-feed fallback as a possible excerpt, keeps the original-source link, and honors publisher access controls. Articles behind a subscription can be opened in a browser where you can sign in. This update is in the current source build and dated Mac package; the running Windows UI has not yet been refreshed. Use the existing guarded Folio launcher only after D: is reconnected and the existing service is identified; the current browser showed the already-running local AI with D: unavailable.

## Current News build — November 22, 2026

The Market feed now uses a sticky filter bar and places full-width story cards before the topic, briefing, coverage, and saved-story panels. The refreshed preview showed the update, but this does not activate a different Windows backend. Open Folio with the existing guarded Folio Market Desk shortcut and preserve the current monitor/database pairing; do not start a second monitor. The visible dashboard warns that the configured local model is already responding but its D: weight file is unavailable, so reconnect D: before restarting the model. Public article text remains subject to publisher availability; saved feed text may be excerpted and some pages are blocked.

## Mac source package refresh — November 22, 2026

Refreshed `outputs/Folio-Mac-source.zip` and `outputs/Folio-Mac-source-20261122.zip` from the existing curated Mac source set after the News layout build. Each archive has 263 files, includes the exact current 33-file production `dist/` and `src/news-pulse.css`, passes ZIP CRC and file-by-file source comparisons, and preserves the Mac launcher's executable permission. Both archives have SHA-256 `bec4d9d498d5e43ef744751b93d415b57a4a1cac9a664da10e4d0b8fbfa81293`. No private database, model weights, environment file, or dependency directory is included. This Windows session cannot execute or visually verify the package on macOS; it remains a D:-independent source package, not a native signed installer.

## News article text clarity — November 22, 2026

- In the Market feed and saved-story list, renamed the text badges and Article text filter to distinguish feed-supplied text from text captured from a public publisher page. The reader now labels those two sources separately, marks feed text as a possible excerpt, keeps public-page completeness unverified, and calls the direct link “Open publisher page in browser.” Reading remains one story at a time; existing access and robots rules are unchanged.
- Read relevant publisher-reader and article-integration test source before this copy change. No tests were added or run. TypeScript and Vite production build passed: 1,705 modules.
- TinyFish was used for a read-only audit of generic public pages, with no tracked company names or private Folio data sent. The AP sample exposed readable content under `main` (6,520 characters); the CNBC sample exposed content under its observed `#RegularArticle-ArticleBody-5` section (3,378 characters). These were TinyFish page results, not Folio-reader captures, and do not establish completeness or availability across all stories. [AP sample](https://apnews.com/article/walmart-quarter-earnings-inflation-consumers-d711a4c1662f1bbcca20593122579f4e) · [CNBC sample](https://www.cnbc.com/2026/11/20/anthropic-ipo-greenshoe.html). No article text was saved in the project.
- Refreshed both D:-independent Mac source archives from the existing curated file list: 263 files each, all 33 current `dist/` files, current reader labels in the compiled bundle, ZIP CRC and file-by-file source comparison clean, launcher executable bit preserved, and no private database, model, credential, dependency, or Windows-runtime paths. SHA-256: `0bd70782f20132c1640bb59350bf62b02fa09684ee39b68fa2221ed229b80646`. macOS execution was not available.
- The local preview (4173) and monitor health endpoint (8766) did not answer from this command session. No service was restarted; this build is not verified active in the running Windows monitor. Continue publisher-by-publisher validation against Folio itself when the existing listener can be safely identified. Respect publisher access controls, and do not claim universal full-text coverage. Continue the existing Folio goal.


## UI simplification pass — 2026-11-22

- Applied shared typography, spacing, controls, focus states, and navigation styling across the main app. Standardized the nested research tabs and company-news lists.
- Reworked Market feed so its search and primary filters sit above the story timeline. Coverage statistics, topic activity, saved stories, source comparisons, web discovery, and the AI briefing remain available in compact expandable sections. Per-story article reading, source links, saving, and AI review remain accessible.
- Removed duplicate Watchlists and Events header actions. Alerts now has one clearly labeled Add rule action; Technicals retains its Create alert rule shortcut.
- No backend, data-provider, or alert behavior changed; no new dependencies or external services added.
- npm run build passed (TypeScript and Vite; 1,708 modules). No tests were run. The in-app browser review covered the main pages and left Folio open on News → Market feed.
