> **Latest source-build and saved-state check — November 20, 2026:** The source build includes IEX trade-interval context and an optional local-AI review. `npm run build` passed (1,699 modules), and changed Python files compiled; no tests were run. The saved database passes SQLite `quick_check`: 81 watching, 2 sold, 3 unverified instruments; 869 discovery leads; 811 ready, 32 queued, 25 error research jobs. The saved-lead reader migration is present. No Alpaca credentials or quote rows are saved.

> The saved source-health rows show Federal Reserve press releases and Google News RSS `ok`, SearXNG unavailable, GDELT timing out on schedule, and both BLS sources paused after Folio received HTTP 403. TinyFish read the official [BLS CPI RSS](https://www.bls.gov/feed/cpi.rss) and [BLS calendar ICS](https://www.bls.gov/schedule/news_release/bls.ics); that does not verify Folio's own request path. The pauses were preserved. This session could not reach the local API/preview or visually inspect the app, so the new backend is not claimed as active in the running service. Use the existing Folio Market Desk shortcut. C: has about 9.17 GiB free; D: about 1.06 GiB, above the 1 GiB floor.

> **Earlier Windows-session snapshot — November 20, 2026:** SQLite `quick_check` is `ok`, and the saved-lead article-reader table has been migrated with zero rows. The current preview returns HTTP 200 and serves the built app bundle. The D: Llama `llama3.2:3b`, SearXNG and Qdrant returned successfully. The monitor API passed its initial launch check but was not reachable from a later Codex command session; use the Folio Market Desk Desktop shortcut to start the Windows service in its user session. Saved state: 81 watching, 2 sold, 3 unverified instruments; 419 source records; 831 discovery leads; 797 ready and 25 error research jobs; 22/23 enabled alert rules; 14/16 enabled issuer feeds; 140 semantic index rows; zero quote rows. C: has about 1.12 GiB free and D: about 1.06 GiB, both above the 1 GiB reserve.

# Folio: usable now

**Updated:** November 20, 2026 (the Windows preview launcher now recognizes the current Vite build; the saved-lead reader database migration is applied.)

> **Windows launch:** The existing Folio Market Desk Desktop shortcut points to the guarded Windows launcher and D: model configuration. Use that shortcut to start the API and open the current frontend; this Codex command session could not keep the service reachable after its process ended.

## Open it

> **Runtime verification:** Preview, local AI, SearXNG and Qdrant responded during this check. API health passed immediately after launch but was not reachable from a later Codex command, so persistent API health still needs confirmation from the Windows user session. Visual review was unavailable.

The Windows desktop shortcut opens the guarded `.cmd`/PowerShell launcher and uses the configured local model on D:. The Mac `.command` source launcher stores Mac data under `~/Library/Application Support/Folio` and does not depend on D:. The Mac package is source, not a native `.app`/`.dmg`; see the Mac quick start for its requirements.
To open Folio on Windows, double-click the **Folio Market Desk** Desktop shortcut. It uses the existing guarded launcher and should start or reuse the monitor before opening the preview. Keep D: connected for local AI; both disks need the 1 GiB reserve.

## What works

- **Quick search:** use the top-bar Search button or Ctrl+K / Command+K to find tracked companies and app sections. Search by ticker, company name or saved group; select a company to open its details. Arrow keys and Enter work in the search field.
- **Watchlist tools:** screen saved names by verification, sold history, price moves or RSI, and sort by company, ticker or available readings. Export shown CSV downloads the current filtered rows with source and date fields; it does not include share quantities or costs. Price screens need price history, and saved readings can be stale.
- **News Pulse:** filter saved items by company, group, source, topic, event wording, excerpt depth and AI-review status. Open the publisher or filing source to confirm context. The source-health disclosure has search and All / Needs attention / Recent filters; paused feeds stay visible there. **Check sources** requests a whole monitor refresh. Resume paused company feeds in Settings → News & sources and topic feeds in Reports → AI & connections, after access is expected to work. Search previews stay leads until reviewed.
- **Personal thesis context:** tracked-company stories can show the two newest matching investment-diary notes. The panel labels them as private context and says they are not sent to the story’s AI review. It appears only when a matching diary entry exists. To add one, open Reports → Documents & diary and save an entry under its company ticker.
- **Local AI:** the configured `llama3.2:3b` endpoint is already serving; the guarded launcher correctly declined to start a duplicate. Analyses may be partial; check the displayed source count, excerpt bounds, uncertainty and full report ledger.
- **SEC and financials:** the last live screen showed 65 of 65 mapped issuers checked successfully recently. Financials and filing links use saved SEC data; current freshness has not been rechecked.
- **Alerts and research:** alerts, reports, events, watchlists, company news, saved research and financials are in the main navigation. Use the inbox filters to review alerts; the previous unread count is time-sensitive.
- **Price action:** Overview and company details use the interactive chart for saved bars, with 1D intraday and 5D/1M/3M/6M/1Y/All daily views, candles when full OHLC data is available, SMA 20/50/200 overlays, volume, and hover readouts. The current Market data screen offers free Alpaca real-time IEX (one exchange), eligible delayed SIP, Massive 15-minute delayed snapshots, and paid real-time SIP. Alpaca snapshots are batched about every 15 seconds for the confirmed watchlist and labeled with source and provider time. The price connector is included in the source build; quotes require private credentials. The new Trade interval review needs two distinct saved IEX samples, compares the same window with benchmarks, eligible saved-group peers and time-matched news, and offers local AI grounded in saved evidence; it does not establish cause.
- **Peer comparison:** Analysis → Price comparison compares up to five verified tracked names over 1M/3M/1Y using exact shared completed-session dates. It labels the selected period and data source and does not fill missing prices or include dividends.
- **News tools:** source reader, story history, saved leads, related saved coverage and source-linked reports help inspect evidence while keeping search leads separate. Possible repeated-headline groups now expand to show each saved publisher link and its publication time. The current project build also preserves revisions to general topic-feed headlines and excerpts, records source-label observations, and lets reports compare substantive corrections without treating a metadata-only date change as a newly published story. Saved discovery history now has a 25,000-lead cap with 90-day expiry and cursor-based older pages; search applies to loaded leads only.
- **AI retry safety:** failed review jobs show a note to inspect their saved error and source first, with a separate Retry button on each job. There is no bulk retry action. No queued job was retried during this pass.
- **Saved review sources:** the build has a collapsed source disclosure per failed review. The updated backend code can return up to 24 deduplicated, validated public HTTPS links with small labels, without prompts or excerpts, but the running API still omits this full list. The frontend compatibility fallback now matches a saved report run only by exact `analysis_job` ID, reads its evidence and comparison evidence, and shows up to 24 safe, deduplicated links. If there are none, it uses an exact `story_evidence_id` match in current archive/news or market evidence. In the live queue, two of the first five visible failures showed one exact story link; **Notable stock alerts** showed **Linked report sources · 24** and noted that more links were omitted; two showed no safe link. Report-run sources may not cover every input to a review. The backend-provided full saved-source list still needs activation in the existing monitor.
- **Shared source links:** the company news archive now lists other active tracked tickers saved against the same canonical article URL. Known tracking parameters and a `www` alias are normalized; the link is exact saved-source metadata, not evidence of a company relationship or price effect.
- **Local related coverage:** primary search uses local embeddings and Qdrant over publisher-feed excerpts and public-page text already saved in Folio; it never fetches article pages. The index is bounded to 160 recent substantive items and embeds at most the first 1,800 characters per item. If embeddings/Qdrant are unavailable or paused, the current source adds an in-memory BM25 keyword fallback over those same saved texts, returning at most six candidates with shared terms. It labels them as retrieval cues, not semantic matches or evidence of the same event. No new data source or database index is needed. Production build passed; runtime activation remains pending because no Folio health listener was available on the expected ports.
- **Saved-lead reader:** backend routes, UI and database migration are present. The migration created `web_discovery_article_reads`; it currently has zero rows, and there are no lead-review ratings. No article was fetched or AI review queued during this setup.

## Current coverage snapshot

The current database contains 831 saved discovery leads, no lead-review ratings, 797 ready and 25 error analysis jobs, and 140 semantic news-index rows. These are saved data counts, not live coverage or market impact.

Current source records: 368 `ok`, 5 `partial`, 3 `error`, 22 `paused`, 18 `resolved` and 3 `setup`. These include different source types and are not a count of independent news providers.

## Known limits

- **Diary preview:** the diary currently has no saved entries, so the new context panel is correctly hidden until you add a company note.
- **Prices and technical readings:** the database currently has zero saved quote rows or market-data credentials. Price-driven panels and alerts remain empty until provider credentials are configured in Settings → Market data and a successful provider check completes.
- **Background discovery:** saved search sources use per-provider schedules and preserve their existing HTTP 403/429 pauses and retry backoff. Their status was not refreshed during this setup; saved candidate links remain unverified leads.
- **Backend activation:** the latest saved database passed `quick_check` and contains the reader migration. API health passed during startup but could not be confirmed from a later tool session; use the Desktop shortcut in Windows. SearXNG and Qdrant returned HTTP 200.
- **Topic-feed revision history:** the RSS excerpt revision table, API route, report evidence handling and News Pulse history panel are included in the current source build. They have not been activated or verified against the running monitor; no service was restarted and no database was changed in this pass.
- **Local resources:** private compressed SQLite snapshots are preserved under `outputs/`; the post-migration copy is `folio-reader-migration-2026-11-20.sqlite3.gz`. C: has about 1.12 GiB free and D: about 1.06 GiB, both above the 1 GiB floor.
- **Local AI activation:** the configured `llama3.2:3b` model file on D: exists and matches its saved size (2,019,377,696 bytes). The model-only launcher now requires port 1235 to pass an exclusive bind check before starting llama.cpp. The guarded attempt correctly declined to start another server; the live `/v1/models` endpoint confirms the configured model is already serving.
- **AI review queue:** the current database has 797 ready and 25 error jobs. Inspect failed items individually; do not retry the whole queue automatically.
- **Delivery:** automatic chat delivery and shared iPhone access are not connected.

## Daily workflow

1. Start at **Overview** to read source health and alert status.
2. Use Overview's **Price action** chart for saved price history, or **Analysis → Price comparison** for exact shared-date comparisons once prices are connected.
3. Open **Analysis → News Pulse**, choose a company or theme, and confirm the original source and date.
4. For AI output, inspect the reviewed-source count, limits, uncertainty and evidence gaps.
5. Add thesis notes under **Reports → Documents & diary** if you want the matching context card on company stories.
6. Review **Alerts** with filters; leave unrelated unread items unchanged.
7. To connect prices, create/sign in to an Alpaca account, select Paper Trading, and generate its key pair. Enter both values only in Folio's Settings → Market data and keep IEX selected for free live one-exchange readings. Folio stores the credentials using Windows user-level protection, wakes its existing collector, and checks a batched snapshot about every 15 seconds. Wait for Settings to show a recent successful check and quote timestamps before using price-based outputs. Never send the secret through chat.

During an earlier backend activation, the existing Folio monitor was restarted through its registered Windows task after a SQLite online backup; `PRAGMA quick_check` returned `ok`. Its health endpoint returned `ok: true`, version `0.3.0`. The current build adds full saved-source metadata support in code, an exact-ID story fallback, and an exact report-run evidence fallback. The refreshed live queue confirmed two story links and 24 exact report-run links for **Notable stock alerts** among the first five visible failures. The full backend response still needs activation. A fresh private online backup of the documented `data/folio.sqlite3` was created at `data/folio-before-saved-source-activation-20261115-1606.sqlite3` and passed `PRAGMA quick_check` (`ok`); confirm the running service uses that same path before restarting. The desktop is unlocked, but Task Manager and Services are at a higher Windows integrity level than the control helper and cannot be read; the CIM query was denied. No tests were run. Current disk readings are listed above.

## Feed efficiency update — November 14, 2026

The active backend uses ETag and Last-Modified conditional requests for successfully parsed company and topic feeds. An HTTP 304 records a healthy unchanged check without downloading or parsing a feed body. Responses are still fully parsed and saved before new validators are stored. Feed sources with more than 100 entries are marked partial and keep conditional polling disabled, so the parser limit cannot be hidden by a 304.

Transient feed failures use persisted backoff, doubling from five minutes up to six hours. Folio honors `Retry-After` on HTTP 503; successful checks and deliberate reconnect/resume clear the delay. HTTP 403 and 429 still pause a feed until you explicitly reconnect or resume it.

## Cross-company story mentions — November 14, 2026

The updated dashboard visibly shows a collapsed **Tracked names matched in headline/excerpt** disclosure on News Pulse story cards. It surfaces other tracked tickers or company names explicitly found in the displayed story text; opening a name switches the company filter while keeping the story visible. This is a navigation aid. A text match does not establish a company relationship, shared event, independent confirmation, or expected market impact.

The browser-side matcher uses the story text already returned by the archive endpoint. The backend was safely restarted, and the current dashboard visibly confirms the disclosure. The current preview launcher checks API health and refuses to replace an unrecognized service on port 4173.

## Price connection — November 16, 2026

Folio already contains a practical semi-live price connector: it polls one authenticated Alpaca snapshot batch about every 15 seconds for all 81 active confirmed symbols. Free Basic includes real-time IEX (one exchange). This is a sampled snapshot, not a continuous tick stream; the quote's provider timestamp remains the freshness source. Market-data endpoints require keys. To connect it, create/sign in to Alpaca, generate a paper-account API key pair, and enter those keys in Folio → Settings → Market data; start with IEX. Do not put the secret in chat. Folio does not place orders.

The November 16 runtime check shows no keys, 0/81 fresh intraday snapshots, 0/81 saved daily histories, and no successful quote check. The source tree already offers delayed and paid real-time SIP choices, but the current running screen has not picked up that UI/backend version. I fixed a source-level bug that had mislabeled real-time SIP snapshots as IEX. The production build and Python syntax check passed. Runtime activation is still deferred until the existing process and database path can be verified; no quote request, service restart, or database change occurred.

Official Alpaca references: [market-data plans and authentication](https://docs.alpaca.markets/us/docs/about-market-data-api) · [real-time data feeds](https://docs.alpaca.markets/us/v1.4.2/docs/real-time-stock-pricing-data).

## AI review queue update — November 16, 2026

Older failed reviews sometimes preserve only a broad error label, not the original model reply or the exact validation check. The current project build now makes that limitation explicit and gives separate wording for recognized response-format and quote/citation errors. It does not reveal raw model output or retry jobs automatically. The database was inspected read-only (`quick_check` = `ok`): 643 ready reviews, 25 failed. No review was retried or modified. The build passed; no tests were run. The running browser UI has not been safely refreshed to verify the new copy. The monitor's process/database identity is still unknown, so do not restart it until that pairing can be checked.

The current price panel shows no saved keys and 0/81 live snapshots or daily bars. Use the existing Alpaca Basic IEX route after entering keys privately. Google News RSS remains healthy; SearXNG and GDELT are retrying on their saved schedule. C: has about 8.22 GiB free; D: is not mounted, so keep Docker and local model services untouched for now.

## Pricing and AI queue evidence — November 16, 2026

The source inspector was audited against the saved failed-review payloads: each of the 25 has saved evidence, with at most 12 unique safe public links, so the current 24-link display cap does not truncate these reviews. The Alpaca snapshot loop had a string-call bug after saving quotes when it tried to write source status; this is fixed in the project source. The running dashboard still has no price key and 0/81 quotes; no live API call or restart has occurred. Tests were read but not run, and the current provider imports without `SyntaxWarning`.


## Broad and semi-live price choices — November 16, 2026

The source build provides:

- Free live IEX: one authenticated batch for confirmed symbols about every 15 seconds. IEX is one exchange, so it is not the full U.S. consolidated market. Paper Only accounts support this route.
- Broad delayed SIP: consolidated one-minute bars queried through Alpaca's historical endpoint with the end time at least 16 minutes old; Folio refreshes about once a minute. Alpaca's official FAQ says historical SIP data can be requested without the paid real-time SIP plan when the end time is at least 15 minutes old, but the account needs SIP-history access. Paper Only accounts are IEX-only.
- Real-time SIP: full U.S. exchange coverage through snapshots, subject to Alpaca's paid plan.

The delayed route also requests a short daily-bar window for session range, volume, and prior close. Every displayed price keeps the feed label and provider timestamp. On a feed change the current-quote cache is cleared; saved intraday history stays intact. Missing symbols remain missing.

To use any route, create/sign in to an Alpaca account, generate a paper API key pair, then enter it in Folio → Settings → Market data. Never send the secret through chat. The current runtime still has no keys and 0/81 price coverage. No API quote request was made; the live monitor was not restarted because its process/database identity is not confirmed. TypeScript/Vite build and Python syntax/import checks passed; no tests were run.

Official references: [market-data plans and authentication](https://docs.alpaca.markets/us/docs/about-market-data-api) · [historical SIP access rules](https://docs.alpaca.markets/us/docs/market-data-faq) · [multi-symbol historical bars](https://docs.alpaca.markets/us/reference/stockbars).

## Semi-live price connection — November 16, 2026

The Folio source includes a broad delayed SIP integration for accounts with SIP-history access. Paper Only accounts are limited to IEX. For the free setup, create/sign in to Alpaca, create Paper Only API keys and enter them privately under Settings → Market data, then choose **IEX · real time · one exchange**. Folio batches active confirmed symbols about every 15 seconds. Delayed SIP can be used only after verifying SIP-history access; real-time consolidated SIP requires an eligible paid plan. Any route needs credentials; no-key scraping is neither a stable nor appropriate price source. Folio does not place orders.

The updated backend is not active in the existing runtime yet. The safe launcher found port 8766 occupied by a service that failed Folio health checks and refused to start a second monitor. Its process identity/database path remain unverified, so do not stop or replace it. The existing database passed read-only integrity checking and has a verified private backup at `data/folio-before-safe-start-20261116-0657.sqlite3`. Current saved work at inspection: 645 ready reviews, 25 errors, 0 running. D: is not mounted; C: has about 8.19 GiB free.

Official references: [Alpaca market-data plans](https://docs.alpaca.markets/us/docs/about-market-data-api) · [historical SIP access rules](https://docs.alpaca.markets/us/docs/market-data-faq) · [multi-symbol bars](https://docs.alpaca.markets/us/reference/stockbars).

## Added official technical news sources — November 16, 2026

Folio's source now seeds five NIST RSS topic feeds: Electronics, Information Technology, Cybersecurity, Standards, and Cybersecurity Insights. NIST's [official RSS directory](https://www.nist.gov/coo/nist-rss-feeds) lists the feeds. Existing Electronics and Information Technology rows in the project database are already enabled with the user's custom labels and have recent successful checks; the source seeder preserves them and adds only missing, unsuppressed URLs when the backend safely starts.

These feeds reuse Folio's existing saved-source collector and research evidence. Company-name matches remain context, not proof of an issuer announcement, and do not create alerts. No new scraper service, package, database table, or external code was added. The seeder is not yet active in the open app because the guarded launcher cannot safely replace the unknown service on port 8766. Its process/database identity must be confirmed before restart.

## Added a second delayed-price route — November 16, 2026

Settings → Market data now offers Massive consolidated snapshots delayed by 15 minutes. Folio uses the already-supported Massive key and checks the confirmed watchlist in one batch about once per minute. Quotes retain their provider timestamp and flow through the existing watchlist, charts, movers, technical context, and alerts. Massive Stocks Starter currently costs $29/month for delayed snapshots; the free plan provides end-of-day data only.

Alpaca Basic provides real-time IEX from one exchange. Historical consolidated SIP bars ending at least 15 minutes ago may be available without the paid real-time plan only for accounts with SIP-history access; Paper Only accounts are IEX-only. Folio requests SIP bars at least 16 minutes late. Completed daily history falls back to IEX if a SIP request is denied. Full live consolidated SIP currently requires Alpaca's $99/month plan. These are options in the app; no account, keys, or subscription were created. The endpoint was not called because no key is saved.

The frontend build succeeded; five Python files passed syntax parsing. No tests were run. The changed source is not active in the open app: the safe launcher still refuses to replace the unidentified service occupying port 8766. Official docs: [Massive snapshots](https://massive.com/docs/rest/stocks/snapshots/full-market-snapshot), [Massive pricing](https://massive.com/pricing), [Alpaca data plans](https://docs.alpaca.markets/us/docs/about-market-data-api), and [Alpaca Paper Only limits](https://docs.alpaca.markets/us/docs/paper-trading).

## Live status refresh — November 16, 2026

The active service is healthy (HTTP 200, version 0.3.0), with 0/81 fresh prices, 0/81 daily bars, no provider keys, and IEX selected. The running Settings page has not loaded the newer Massive delayed-snapshot collector. The rebuilt frontend now reads the backend's supported-feed list and hides providers an older backend does not yet implement. It also displays a cross-page warning when local AI is responding but its configured D: model file is unavailable. The rebuilt screen was opened and showed that warning against the live API.

SEC was 65/65 recent, Google News RSS discovery was healthy, and SearXNG/GDELT remained in retry/backoff. The local model responds while loaded; reconnect D: before restarting it. The live process PID and database path remain inaccessible from the current Windows session, so no restart was attempted. The refreshed build passed (1,676 modules); six Python modules passed AST parsing. No tests were run, no credentials were saved, and no quote request or database change occurred.

## Best route for semi-live prices — November 16, 2026

The current Folio source already supports a batched Alpaca snapshot about every 15 seconds. Free Basic IEX is the recommended first connection: live prices from one exchange, with the existing portfolio, chart, mover, technical, and alert features consuming the same timestamped data. The 81-name list is better served by Folio's batch REST request than Alpaca Basic's 30-symbol WebSocket cap. Create/sign in to Alpaca, generate paper-account keys, and enter them privately in Settings → Market data. Folio does not place trades.

The active API's last read-only status was healthy, with IEX selected but 0/81 fresh prices, 0/81 daily bars, and no saved provider key. The running screen supports the older Alpaca path; Massive delayed snapshots exist in source but are not activated in the current service. The side build's same-provider IEX worker samples every two hours and should not be started alongside Folio. No key or quote request was made in this check. Keep the existing runtime running until its process/database identity is verified.

## Current price setup check — November 16, 2026

Settings → Market data visibly offers four routes: free live Alpaca IEX, Alpaca historical SIP bars delayed at least 16 minutes for accounts with SIP-history access, Massive consolidated snapshots delayed 15 minutes, and Alpaca real-time consolidated SIP with the required paid entitlement. IEX is selected. The monitor reports no provider keys, Setup needed, 0/81 fresh intraday quotes, and 0/81 daily histories. No price endpoint was called in this check.

**Recommended setup:** Use the existing Alpaca Basic IEX connection first. Create/sign in to Alpaca, generate a paper-account API key pair, then enter both values privately under Folio → Settings → Market data. The collector batches all confirmed active symbols about every 15 seconds. This gives live IEX observations from one exchange, not full-market consolidated coverage. It powers the existing Folio price views and alerts; it does not place orders. Never paste the secret into chat.

Consolidated delayed prices are available through Folio's existing free SIP-history route, requested at least 16 minutes behind the current time, or through Massive's paid delayed snapshot plan. Full real-time consolidated SIP requires an eligible paid subscription. Choose a paid plan only if you want that coverage and accept its cost. Unofficial no-key scraping is not a dependable or suitable source for Folio prices.

Official provider references: [Alpaca plans and authentication](https://docs.alpaca.markets/us/docs/about-market-data-api), [Alpaca feed documentation](https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data), [Alpaca historical SIP rules](https://docs.alpaca.markets/us/docs/market-data-faq), [Massive snapshots](https://massive.com/docs/rest/stocks/snapshots/full-market-snapshot), and [Massive pricing](https://massive.com/pricing).
## Latest chart improvement — November 16, 2026

Overview and company-detail saved-price charts now include a collapsed **Saved source context in this chart range** section. It lists saved, exact-ticker news, issuer updates, filings, and dated earnings inside the displayed price-history dates. Original HTTPS links, source names, dates, and total count are shown. It does not claim that a source caused a price move; source capture and ticker mention can be incomplete or indirect. The section appears when at least one price bar establishes a chart window.

Build verification passed (TypeScript and Vite, 1,676 modules); no tests were run. Market data still needs the user's Alpaca key pair. The open Settings screen shows IEX selected and 0/81 fresh quotes. C: has 7.65 GiB free; D: is not mounted; Docker's Linux engine pipe is absent. No service restart or database change occurred.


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

The existing Alpaca connector can provide free, full-market historical SIP bars with roughly 16 minutes of delay only for accounts that have SIP-history access. Alpaca's [official market-data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq) says requests ending at least 15 minutes ago do not require the paid real-time subscription; its [Paper Only rules](https://docs.alpaca.markets/us/docs/paper-trading) limit those accounts to IEX. The other free option is live IEX snapshots, about every 15 seconds, from one exchange. Full real-time consolidated SIP remains paid. The price selector and analysis guidance now explain these choices accurately. npm run build passed; no tests were run.

To activate prices, create/sign in to a free Alpaca account, generate API keys, and enter them only in Folio Settings → Market data. No account or keys were created here. Windows currently does not see D: and no Folio listener is available on the expected local ports, so no quote has been verified and this source update is not active in a running monitor. Do not start a second service or model while that remains unresolved. No external code or package was added; I checked Alpaca's official API docs and reused Folio's existing provider and history endpoint.

## Price setup recommendation and side-build merge — November 16, 2026

Folio already has the suitable low-cost route for semi-live prices. Start with free Alpaca live IEX: Folio batches confirmed symbols about every 15 seconds, though IEX covers one exchange and can be quieter. Broad delayed SIP is an optional route for accounts with SIP-history access; Paper Only accounts are IEX-only. Current Alpaca docs allow eligible accounts to request historical SIP bars once the requested end time is at least 15 minutes old. Live consolidated SIP is paid. No user account or API key was created; prices remain unverified until the user enters keys in Folio Settings → Market data.

I reviewed Twelve Data's official Basic tier as a no-brokerage alternative. Its current pricing lists 8 API credits/minute and 800/day; its credit examples charge by symbol, and Basic WebSocket testing is limited to eight simultaneous trial symbols. That makes it a poor fit for repeated full-watchlist refreshes, so no additional provider or package was added. The side-build's background IEX collector was not duplicated because the main Folio collector already polls the same source more frequently and stores feed-tagged quotes/bars.

The useful side-build story-reader flow is integrated: a saved public HTTPS article can open in a dedicated Folio desktop window; Folio's saved excerpt/AI review stays in the main app, the original browser link remains available, and the new window does not receive the main-window app capabilities. No article is fetched or analyzed just by opening it. Tauri's official v2 capability documentation was checked; the window-creation permission is scoped to `main` only.

`npm run build` passed (1,685 modules); the Tauri capability file parsed and its window scope was checked. Side-build tests were read to preserve the expected safe-link and excerpt behavior; no test suite was run. No provider call, account signup, service restart, database change, or live-window visual check occurred. At the last runtime check D: was absent and no Folio listener was available, so these source changes are not confirmed active in a running app.

References: [Alpaca plans](https://docs.alpaca.markets/us/docs/about-market-data-api) · [Alpaca historical SIP access](https://docs.alpaca.markets/us/docs/market-data-faq) · [Twelve Data pricing and credits](https://twelvedata.com/pricing) · [Twelve Data WebSocket limits](https://twelvedata.com/docs/websocket/websocket-getting-started) · [Tauri v2 capabilities](https://v2.tauri.app/security/capabilities/) · [Tauri v2 WebviewWindow](https://v2.tauri.app/reference/javascript/api/namespacewebviewwindow/).


## Market benchmark context — November 16, 2026

Daily moves now shows SPY (broad U.S. market), QQQ (Nasdaq-100) and SMH (semiconductors) as separate reference quotes. The existing selected-feed batch fetches them alongside confirmed tickers; a new small table holds only the latest reference quote. They are excluded from Folio's instrument list, holdings math, and company-alert evaluation. Individual movers can show percentage-point differences only when both observations are recent, from the same provider feed, and on the same local market date. The copy notes that actual trade timestamps may differ and that context is not cause or a forecast.

This behavior was adapted from the supplied side-build benchmark design while reusing Folio's current provider collectors; no new poller, service, library, or external code was added. The official Alpaca [multi-symbol snapshot documentation](https://docs.alpaca.markets/us/reference/stocksnapshots-1) was checked for the existing batch endpoint. Frontend production build passed (1,688 modules) and backend syntax parsing passed. Relevant test sources were read; no tests were added or run. No live request or database operation was made. Current runtime still has no Folio listener and D: remains unavailable, so activate and inspect the panel after safe startup and private price-key setup.

## Saved discovery history — November 16, 2026

The build now keeps up to 25,000 saved search leads for 90 days and lets News load older groups of up to 500 on demand. This preserves more index history without adding traffic to the search providers. When the database reaches its cap, Folio warns that the oldest leads may expire sooner. The current saved database still contains 500 leads; it was inspected read-only and not migrated. The updated backend has not been activated in the running Folio instance.

## Latest live follow-up — November 19, 2026, 11:19 PM ET

- Folio API, preview, local model, SearXNG, and Qdrant returned HTTP 200. The authenticated live state says local AI is ready. Its 25 failed reviews comprise 2 JSON parse errors, 10 other analysis errors, 1 citation mismatch, 7 evidence/safety rejections, 2 advice rejections, 1 unsupported source-credibility claim, and 2 generic local-review failures. Several SEC retry payloads would fetch SEC again; the remaining publisher excerpts are short and old. No review was retried. Alpaca credentials are absent, so live/semi-live prices remain unconnected.
- The three current source errors are the official issuer-page history check, Federal Reserve press releases (HTTP 404), and GDELT (timeout, on its saved retry). Four sources are partial. HTTP 403/429 pauses and scheduled backoff remain in force; no blocked or timed-out source was forced.
- The official Fed RSS directory still links to `/feeds/press_all.xml`, and that URL returned 404. The official 2026 archive page still lists dated releases. The feed was not replaced with unverified scraping. Official sources checked: [Fed RSS directory](https://www.federalreserve.gov/feeds/feeds.htm) and [2026 release archive](https://www.federalreserve.gov/newsevents/pressreleases/2026-press.htm).
- Enabled the existing per-user Windows sign-in startup via Folio's launcher. Task Scheduler could not be queried, so it used the per-user Startup shortcut. The shortcut points to this installation's guarded launcher with browser opening disabled; it checks the D: model and 1 GiB disk floor, then reuses healthy services. API, preview, model, SearXNG, and Qdrant remained healthy afterward.
- Created `outputs/Folio-Mac-source.zip` (268 files, 1,356,106 bytes) and `outputs/stock-monitor/START-MAC.md`. It includes the Mac launcher, app source, built web UI, and Tauri source; it excludes `data/`, credentials, the private database, Windows runtime, and model files. On Mac, new data goes under `~/Library/Application Support/Folio`; the launcher uses Chrome/Edge app-window mode when available and falls back to the default browser. Python syntax and archive integrity passed; tests were not run, and macOS execution was not available to verify.
- This is a Mac source package, not a signed/notarized `.app` or `.dmg`. The current Windows desktop launch remains the Edge app window; no native NSIS installer is in this checkout. No Rust toolchain is installed here, and the Mac build requires a Mac runner. C: had 1.14 GiB free and D: 1.06 GiB, both above the 1 GiB floor. Keep the existing goal active.

## Sampled IEX trade history — November 20, 2026

The rebuilt company detail view now has a separate sampled-trade history chart for confirmed active companies. With an Alpaca IEX connection configured, Folio saves at most one observation per company every two hours from its existing snapshot request, labels both the trade time and Folio check time, and keeps 35 days. It offers 24-hour, 7-day, and 30-day views, collapses repeated stale trade timestamps, and clearly labels the prices as prints from one exchange rather than consolidated quotes. The daily and minute-bar charts remain the primary chart views.

No Alpaca credentials are saved, so sampled trade history stays empty until a future account/key setup. The local model status returned `ready` on D:. The production UI build passed. The guarded Windows launcher passed its health check, authenticated history request, logout, and current-bundle check during the same launch. SQLite `quick_check` returned `ok`. C: had 1,184,657,408 bytes free and D: had 1,141,891,072 bytes free at the latest check, both above the configured 1 GiB floor. The updated Mac source package is `../Folio-Mac-source.zip`; it remains D:-independent and is not a native `.app`/`.dmg`.

## Current runtime and first-open behavior — November 21, 2026

When Folio has no explicit URL view or saved page preference, it now opens the Overview dashboard. Existing saved navigation choices still win. Build verification passed and the refreshed Mac source package includes the same compiled app and UI. The current app preview and API are reachable. Read-only state shows 81 active verified instruments, 2 sold, 3 needing verification, 22 active alert rules, and 224 unread alerts. Local `llama3.2:3b` analysis is ready. The tracked list has no price quote rows; prices and IEX interval context stay empty until market-data access is configured.

News and filings remain useful but incomplete: Google News RSS and Federal Reserve releases are checking successfully; SearXNG is not reachable; GDELT is retrying on its schedule; several publisher and government feeds are paused after 403/429 responses. Folio keeps these pauses and reports coverage gaps. C: had 8.01 GiB free and D: 1.06 GiB; D: is only about 65 MiB above the requested 1 GiB reserve. Avoid container startup and large installs until there is more D: space.


## Latest working check — November 21, 2026, 4:30 PM ET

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

## Mainstream article text update — November 22, 2026

Folio now checks public structured Article/NewsArticle articleBody text when it is materially longer than the visible article and closely matches its words. It does not replace a visible article with a longer unrelated payload. The reader still blocks publisher content marked isAccessibleForFree=false and continues to honor the existing public-access and robots checks. Extractor version 3 causes an older saved capture to refresh the next time the reader is explicitly opened.

The regression set now includes the observed CNBC article-body class names, its related-quote and related-coverage modules, paragraphs after those modules, matching and unrelated structured bodies, and the existing paywall case. All 50 publisher-reader, article-integration, and news-reading tests passed; Python syntax compilation passed. The refreshed D:-independent Mac source archive contains 263 files (1,167,244 bytes), passes ZIP CRC validation, preserves the executable Mac launcher, and excludes private databases and model weights. SHA-256: 4e98d6d09973d2a88551007c204701d68cd4ad397b689214ffa4e3d5c52578a0.

I inspected CNBC's current public page and its structured Article fields with TinyFish. The page exposed the article's paragraphs but Folio's open News view still showed an older saved 384-word capture containing a related-coverage widget. The updated reader has not been confirmed active in that running monitor. This session cannot verify or safely reload the monitor, so do not treat the open copy as refreshed. Public page access varies by publisher and account; gated text is not retrieved, and completeness remains unverified unless the page says otherwise.

## News reading update — November 22, 2026

In the broad News timeline and saved stories, the first click on **Read article** now opens the panel and fetches text for that single selected story. It is still an explicit, on-demand request; reading does not change the story's read/unread state. The reader shows all text the public page or publisher feed supplies, along with its source and completeness limits. Feed text is labeled as a possible excerpt. Paywalls and access restrictions remain in force. This source/UI change is built into `../Folio-Mac-source-20261122.zip`; it has not yet been loaded into the Windows runtime.


## News page — November 22, 2026

The Market feed is reorganized for reading: a compact sticky filter bar remains available while scrolling, and recent evidence is full-width ahead of secondary coverage panels. Time window, company, group, source scope, event wording, source detail, article-text availability, AI status, order, and story search remain available. Each result keeps its source link, saved text status, local analysis, and **Read article** control where supported.

Full text is publisher-dependent. Folio shows text it can save from publicly readable pages or publisher feeds and labels feed text as a possible excerpt. A live News result showed a public-page capture; another New York Times story was labeled publisher access blocked. Do not bypass paywalls or treat a feed excerpt as a complete article.

The updated production build passed and was loaded in the existing `127.0.0.1:4173` browser preview. The Windows monitor was not restarted or reconfigured, and backend activation is not claimed. No tests were run in this pass. The dashboard still warns that the local model is responding while its D: weight file is unavailable; reconnect D: before restarting that model.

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
