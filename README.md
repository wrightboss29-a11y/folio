# Folio

A private stock monitor for Wright: your company universe, manually entered holdings, source-linked company events, live-session and daily technical readings, and synchronized alerts.

On this Windows PC, Folio uses the existing **Llama 3.2 3B Instruct Q4_K_M** model directly from the external D: drive. Its desktop shortcut opens the monitor while local AI prepares in the background. With local analysis enabled, the monitor checks for the configured model every 30 seconds and attempts startup after D: reconnects and resource checks pass. News and selected-filing analysis are enabled. Windows provider keys saved through Settings use account-bound DPAPI protection; the app database and logs are not encrypted. See [START-WINDOWS.md](START-WINDOWS.md) for the current launcher, memory/disk checks, and model limits. Earlier Mac/Qwen notes below describe that separate historical setup.

## Research update — 0.3

Open **Financials** to compare SEC-reported quarterly or annual company fundamentals, view revenue, income, diluted EPS, cash flow, capex, and balance-sheet facts, and open the original filing behind a value. Folio only derives free cash flow when both reported inputs are available for the same period; unsupported and missing values stay blank. Open **News** and **Reports** for company news, a seven-day source-linked market theme radar, a one-click local AI briefing that synthesizes the latest company and market evidence around your AI/infrastructure universe, scheduled source-grounded reports, document sections, your diary, and coverage tracking. Broad publisher mentions stay in research rather than creating noisy alerts; direct issuer releases and SEC filings continue to follow alert rules. Read [RESEARCH.md](RESEARCH.md) for PC/Mac setup and the exact feature/data limits. Folio remembers **Daily briefing setup** as the report destination and can open that chat while you copy a report. Unattended posting remains pending a supported bridge; existing chat schedules are unchanged.

### Public article reading

Background discovery retains up to 25,000 search leads, normally for 90 days. Up to 1,000 of the most recently rated Useful leads are protected from routine age and capacity cleanup; clearing or changing a rating removes that protection. **Useful leads across the archive** loads those links directly without paging through newer results, filters them by title, publisher, or preview, and opens one in Folio's existing source reader. **Search all saved discovery leads** can filter the full archive by rating before results are paged. These remain search leads and should be checked against their original sources.

In News, **Read article** opens the saved story's reader and requests its public page. Folio expands all text it captured and labels the source, word count, capture limit, and whether completeness is verified. **Refresh text from publisher** can re-read a saved page even when Folio did not hit its own length limit; if the publisher blocks the refresh, the existing saved copy stays visible. If a page is blocked or unavailable, it shows publisher-supplied RSS/Atom text when available and labels it as a possible excerpt. The reader version is saved with each page capture; after an extraction improvement, an older cached copy is refreshed the next time you request it. On desktop, Folio can open the publisher page in a separate Folio window; the browser link opens your browser so you can sign in with a subscription you already have. A background-discovery lead can also be read without promoting it to confirmed News or triggering alerts. You can request a one-off lead read, or turn on **Reports → AI & connections → Read public pages for saved search leads I mark Useful** (on by default) to queue only leads you explicitly rate Useful. Background reading is limited to one page every 15 minutes and six pages per rolling 24 hours. Folio checks public HTTPS destinations and `robots.txt` at every redirect, fails closed when site rules cannot be confirmed, stops at subscriber gates or access restrictions, and keeps response/text sizes bounded. Reads honor a publisher's `Crawl-delay` and `Request-rate` when supplied, with a 30-second minimum between reads to one host. If local AI and automatic news analysis are enabled, readable text may enter the existing bounded review queue. The separate manual reader remains available when automatic reading is off.

News also includes an on-demand cross-source comparison builder for two to eight saved stories about one confirmed, active company. The local model receives bounded saved excerpts, returns source-linked similarities, differences, disagreements, and uncertainties, and makes no claim that different domains prove independent reporting. The action reads saved records only; it does not fetch articles or run automatically. Comparisons are rejected when sources are stale, future-dated, from different companies, or the same canonical article link.

In News → Coverage and activity, **Publisher article access** summarizes the distinct public-page URLs Folio checked or captured over 7, 30, or 90 days. It reports saved page text, blocks, unavailable pages, and Folio capture-limit hits by publisher domain. This is based on stories you requested Folio to read; it does not crawl publishers or guarantee full-text availability.

### Earnings-call transcript import

In Reports → Earnings & releases → Earnings call transcripts, search for a public transcript lead and choose **Review page text** or **Review PDF text**. Folio shows the extracted text separately; choose **Replace draft with this text** to use it, then save or analyze. Existing draft text is preserved while the read completes. PDF reads reuse the installed `pypdf` library, cap downloads at 5 MB and extraction at 100 pages/118,000 characters, and reject scanned-only PDFs because OCR is not configured. Both page and PDF reads use Folio's public-HTTPS, redirect, robots, and rate-limit checks and fail closed when the publisher's rules cannot be confirmed. If a source is blocked, use a transcript you can access via paste or the existing PDF upload. Local analysis continues through the existing transcript-review flow. This adds no package or public endpoint.

The existing local Qdrant news index now uses publisher-supplied feed text and recent public-page text that you already chose to read, when those excerpts add detail beyond the headline summary. Query and index embeddings remain on the local LM Studio endpoint. The index still caps itself at 160 recent substantive items, only embeds the first 1,800 characters per item, and pauses below the 1 GiB disk floor or while the local AI queue is busy; it does not fetch pages itself. When the embeddings or Qdrant service is unavailable, the current source falls back to in-memory BM25 keyword matching over those same saved texts, with shared terms shown to the reader. Those are discovery cues, not semantic matches, event identity, or confirmation.

## What is implemented

- React/TypeScript dashboard with Overview, Watchlists, Portfolio, Events, Alerts, Updates, Technicals, News, Reports, Analysis, Options Lab, Financials, and Settings (the `View` list in `src/App.tsx`).
- All supplied groups, overlapping memberships, sold history, research themes, and unresolved names. The seed contains **86 unique records**, including NOWL and two unresolved company names. This is an October snapshot, not a statement of current ownership.
- Explicit instrument confirmation, editable groups, manual fractional shares and average USD purchase costs. Unpriced holdings remain missing; partial totals are labeled.
- The Portfolio view summarizes largest-position weight, combined top-three weight, an effective-position concentration measure, and exposure by saved group. It labels incomplete price coverage and overlapping groups explicitly; it does not estimate correlation or total risk.
- Portfolio positions also show their own 252-session average distance, 52-week range position, 21-session return, RSI(14), and 20-session drawdown next to the concentration view.
- Persistent SQLite records and device-shared read/snooze state. No broker connection or order execution.
- SEC submission polling, RSS/Atom company feeds, quiet first-sync baselines, idempotent alerts, confirmed calendar events, and reminders.
- Recent SEC Form 4 filings can be enriched from the original structured ownership XML with the reporting owner and role, transaction date/code, acquired or disposed shares, reported price, and shares following the transaction. The exact linked filing remains the evidence; unrecognized or unavailable XML leaves the original filing alert intact. Folio labels these as issuer-reported rows and makes no inference about insider intent or market impact.
- Company-news alerts now include explicit material-release headlines such as product launches, commercial availability, customer contracts, manufacturing-capacity changes, and major facility openings. Routine webcasts, blogs, and general market roundups do not trigger this alert path; source stories remain available in News.
- Automatic U.S. economic-event dates from the official BEA schedule and two-day FOMC dates from the Federal Reserve. Folio refreshes them every six hours, links each item to its official source, protects synced dates from accidental deletion, and includes a global macro-calendar alert rule. BLS calendar support is implemented from the [official iCalendar subscription](https://www.bls.gov/schedule/news_release/), but BLS's calendar and RSS endpoints currently return HTTP 403 to this monitor, so BLS release dates are unavailable until access is restored. Fed policy announcement times are not specified by its schedule, so Folio shows date-only reminders on meeting day rather than inventing a time.
- Broadcom's [official RSS Event Calendar](https://investors.broadcom.com/rss-feeds) is also polled for explicitly dated earnings calls and company events. Its date, time, and Eastern Time zone are read from each calendar title; the original event page remains linked. An empty future schedule is reported as a successful check, not as an outage.
- AMD's [official investor-relations calendar](https://ir.amd.com/news-events/ir-calendar) is polled for its upcoming events. Folio follows only AMD-hosted Add to Calendar links, reads the issuer's iCalendar date and time-zone fields, and links back to the event when the calendar record provides that URL. Duplicate same-day AMD events are avoided, and an empty upcoming schedule is a healthy check.
- The Market calendar has independently saved category filters and exports the upcoming 12 months to an importable `.ics` file. Export respects the selected categories, preserves issuer/Fed date-only events as all-day entries, and includes source links. Bloom Energy’s official event RSS is polled every six hours; the feed confirmed the saved Oct 22, 2026 earnings date without adding a duplicate.
- Confirmed company and earnings dates include their automatically prepared local-AI evidence brief when available. The calendar refreshes brief status through a compact, authenticated endpoint while open, shows source-linked facts and inferences, and flags outputs that only restate a figure or lack comparable quarterly evidence.
- Folio also polls the U.S. Treasury’s official daily par-yield table every six hours and adds the latest available 3-month through 30-year rates to macro evidence for the daily briefing. It reports deterministic day-over-day basis-point changes, allows up to seven days of Treasury data in that report, and labels the rates as indicative bid-side par yields without an exact publication time; it does not claim they caused equity moves. The collector is active and its latest successful observation is dated October 20, 2026.

- Massive end-of-day historical prices, a paced request queue, Wilder RSI(14), SMA20/SMA50/SMA252 (52-week average), distance from that average, 52-week range position, volume ratio, drawdown, and threshold-crossing alerts.
- A top-bar quick search (Ctrl+K / Command+K) finds active tracked tickers, company names, saved groups, and main sections; choosing a company opens its existing detail view.
- Optional Alpaca market-data connection: save a key pair privately in Settings to poll snapshots and intraday bars for confirmed tracked symbols. Free Basic gives live IEX prices from one exchange. Historical delayed SIP can be queried at least 15 minutes behind without the paid real-time plan only when the account has SIP-history access; Alpaca Paper Only accounts are IEX-only. Real-time consolidated SIP needs the paid plan. Historical daily bars fall back to IEX when SIP is denied. Those bars power price charts, performance, technical indicators and technical alerts. Massive remains optional for its separate end-of-day dataset and publisher news; Folio does not place trades.
- The Overview and company detail views include a responsive, interactive SVG price chart with daily 5D/1M/3M/6M/1Y/All ranges, saved intraday 1D bars, candles when complete OHLC fields are available (line fallback otherwise), toggled SMA20/50/200 overlays, volume, and hover inspection. Analysis → Price comparison charts up to five verified tracked symbols using exact shared completed-session dates over 1M/3M/1Y. The chart is built with existing React/SVG and introduces no charting package; empty or incomplete histories stay explicit rather than being estimated.
- Company detail also shows a sampled IEX trade chart from the existing Alpaca snapshot requests. Confirmed active companies are sampled no more than once every two hours, retained for 35 days, and charted by distinct provider trade timestamps; repeated stale prints do not create artificial price changes. It is explicitly a one-exchange observation, not a consolidated quote or a substitute for the main daily/intraday chart. No additional market-data poller or credential setup is added.
- A Technicals-page market pulse summarizes latest-session advancers/decliners, names above/below their 52-week average, RSI outliers, and moves of 5% or more across confirmed tracked instruments. It shows data coverage and date; it is a personal-universe snapshot, not whole-market breadth or a causal explanation.
- Analysis → Daily moves includes SPY, QQQ and SMH reference returns when the selected provider supplies them, plus optional same-feed, same-session comparisons for individual movers. Reference funds are stored separately from tracked companies and never become holdings or company alerts; trade times can differ and the comparison does not identify causes.
- A group trend map compares the percentage of confirmed names above their 50-session and 252-session averages, plus median one-month return and realized volatility for each overlapping tracking group. Coverage denominators are shown, so missing price history is not counted as weakness. Requires daily price history.
- The Technicals table adds trend alignment against the 20-, 50-, and 252-session averages, 21- and 63-session returns, 20-session annualized realized volatility, and 14-session ATR as a share of price. When an intraday snapshot is connected, close-based readings use its selected-feed price, current high/low, and session volume as a provisional bar; otherwise they use completed daily bars. Horizon values remain blank until enough history exists.
- Options Lab expiration-payoff comparisons for long calls/puts, debit/credit spreads, covered calls, protective puts, cash-secured puts, long straddles, and long strangles, against cash shares, smooth and volatile 2× daily-reset illustrations, and estimated margin exposure. Share-backed and cash-secured structures include their shares or collateral requirement. Scenario returns are normalized to the same account capital; option returns are also shown on debit or maximum loss risk, as appropriate. A scenario outperformance map counts where the selected option P/L is higher than each 2× or margin comparison across the nine displayed price endpoints; it is explicitly not presented as odds. Set a maintenance threshold to see a simplified estimated breach price and scenario flags; this does not model broker-specific or intraday liquidation. Optional Black–Scholes analysis estimates position Greeks, a volatility-based expected move, a model net premium, and risk-neutral break-even probability from manually entered implied volatility and rate. Volatility strategies compare both profitable break-even tails and require the combined call-plus-put premium. Folio does not provide an options chain or order entry. The model assumes European exercise, no dividends, and flat volatility; its probability is not a forecast. The volatile path is a simplified scenario, not a historical backtest or forecast.
- Per-computer notification controls with permission, test, pause, duplicate suppression, startup catch-up, and quiet-hour/snooze handling while Folio is open. Installed Mac and Windows apps use Tauri's native notification plugin; web use keeps the browser notification path. Optional encrypted Web Push and an installable iPhone Home Screen web app are also available.
- Local AI news analysis runs source-by-source for dependable citations: up to 12 company stories on request or when scrolled into view, plus up to four fresh market RSS excerpts queued at startup and as Market themes stories enter view. Thin headline-only items and evidence older than 48 hours are skipped for the automatic market path; stable job IDs prevent repeat work across startup and scrolling. Results separate exact source facts from tentative implications and uncertainty. This analyzes stored excerpts only; it does not browse the web or provide complete real-time coverage.
- RSS and Atom ingestion keeps the richest publisher-supplied body available (`content:encoded`, Atom content, summary, or description), removes script/style markup, and bounds saved excerpts to 5,000 characters. This gives automatic and manual analysis more source context when a feed includes it; Folio does not fetch article pages or claim to have read a full article when the feed provides only a headline or short summary.
- Financials now has a one-click AI earnings review that reads up to four stored SEC-reported quarters, links every quoted fact to its filing, and separates reported numbers from tentative business implications. It does not invent consensus, guidance, or market reaction, and does not claim the reported figures caused a stock move.
- Market Themes adds a one-click, cross-source 24-hour briefing and opens the saved report. It combines recent tracked-company releases/filings with connected macro, policy and industry evidence, then asks the local model to connect developments to AI compute, semiconductors, cloud, optical networking and power while distinguishing reported holdings from watchlists and inference from facts. Source URLs remain in the report; missing inputs appear as coverage gaps. The report never emits buy/sell calls.
- Local analysis uses a bounded evidence window sized for the configured 8K-context model. If the source list is larger, Folio labels how many excerpts the model reviewed while retaining the complete source ledger in the report; this avoids silently presenting a partial AI review as complete.
- Reports now has a read-only Reflexio bridge for recent deep-research runs and completed reports, with an automatic status check on Overview. It expects the Reflexio API on loopback port 8765; it never submits a run or triggers a paid model call. The Reflexio install still needs its local API endpoint configured to 8765 before this connection becomes live.
- Authentication, local-only binding, source health, record export, SQLite backup, tests, Windows startup scripts, and Mac/Windows build workflow.

## Open the app on this Mac

The service normally runs at **http://127.0.0.1:8766**. On Windows, the guarded launcher tries 8767, 8768, and 18766 if the default is unavailable, and reports the selected local port. Open that URL on the service computer. Localhost sign-in is automatic. Other devices must use your private HTTPS address and access key at the selected port.

For the source project, install Node.js 22 or newer, pnpm 10 or newer, and Python 3.11+ (Python 3.12 recommended), then (CI builds and tests with Node 22 and pnpm 10; the desktop release workflow uses Node 22 and pnpm 10; see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)):

```sh
pnpm install --frozen-lockfile
pnpm build
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m backend.server
```

The Python service core uses the standard library. Its requirements install Trafilatura for a second local extraction pass on already-fetched public article HTML, enable optional Web Push, and supply the IANA timezone database required on Windows. The article readers remove related-story and quote-widget modules when the publisher marks them in its page classes, while retaining article paragraphs below them. When a publisher exposes a longer structured articleBody, Folio can use it if it closely matches the visible story; pages marked isAccessibleForFree=false remain blocked. These fields follow [Schema.org Article](https://schema.org/articleBody) and its [free-access flag](https://schema.org/isAccessibleForFree). This improves some page layouts but cannot guarantee complete text from every publisher. On Windows, use .venv\Scripts\python.exe instead of .venv/bin/python.

For a source installation on a Mac, `scripts/Open Folio.command` opens the existing local monitor or starts one and waits for it to become ready. A new installation stores its database under `~/Library/Application Support/Folio`; an existing source installation with `data/folio.sqlite3` keeps that database. `FOLIO_DATA_DIR` can select a different directory explicitly. The launcher does not require a Windows D: drive. Local AI is a separate setup: a Mac-compatible local model runtime and model must be configured on the Mac if AI analysis is wanted. Copying a Windows model configuration alone does not install a Mac runtime. This source launcher is not a packaged or notarized Mac app.

For frontend development, start the Python service, then `pnpm dev`. Vite forwards `/api` to localhost:8766.

## First setup: your real data

1. **Confirm companies:** In Watchlists, open the edit control on a company. Check the ticker, listing, and company identity, then check the confirmation box. Until confirmed, a name does not receive prices, event alerts, or a holding.
2. **Enter holdings:** Open Portfolio → Add holding. Enter the quantity and average purchase cost. Enter zero shares to remove a current position. To mark a held instrument sold, remove its position first, then change its status.
3. **Connect SEC:** In Settings, enter a real descriptive contact identity, such as `Your Name your-email@example.com`. SEC uses that User-Agent on outbound requests. Exact ticker-to-CIK matches are mapped from SEC's directory; an explicit CIK can also be entered in the company editor. The first successful poll saves a quiet baseline; later filings notify.
4. **Connect prices and charts:** In Settings → Market data, save your Alpaca key ID and secret, then choose real-time IEX first. A Paper Only account is enough for free live IEX, polled in one batch about every 15 seconds. Delayed SIP is an optional broad-market route for accounts with SIP-history access; Paper Only accounts cannot use it. Real-time SIP across all exchanges requires the paid plan. Folio stores keys privately and loads completed daily history on a paced queue; historical daily bars fall back to IEX if SIP is denied. Massive is optional for its separate end-of-day dataset and publisher news; do not paste provider keys into chat, source files, or frontend code.
5. **Company releases:** Settings → Add feed accepts an official **RSS or Atom feed URL**, not a general investor-relations webpage. Some issuers do not offer feeds. Configure only sources you have checked. First successful feed ingestion also stays quiet.
6. **Calendar:** Add an earnings date or other company event with its original HTTPS source. Times entered in the form use the device's displayed timezone and are stored in UTC. Dates are manually confirmed; edit by deleting and re-adding if a company reschedules.
7. **Alert rules:** The three default rules cover filings, company releases, and earnings reminders for confirmed companies. Rules are additive: any enabled matching rule can trigger an alert. Disable a global rule if you want only selected groups or companies. Your configured database includes technical alerts for RSI below 30/above 70, absolute daily moves of at least 5%, volume ratio at least 2, 20-session drawdown at least 15%, SMA20/SMA50 crosses, new 252-session highs/lows, and crossing the 52-week average. These signals require sufficient fresh closing-price history.

Your configured local database contains 81 verified active instruments, two sold records (INTW/FBL), and three unresolved names/listings (ABB, Solaris Energy, Atepilat). VCX is the NYSE-listed Fundrise Innovation Fund; BNKU is a 3x bank ETN; NOWL is GraniteShares 2x Long NOW. The NOWL sell-order note is preserved as unconfirmed trade history, never a current holding or completed fill. Current quantities and purchase costs remain blank.

The supplied SEC contact is saved, with 65 eligible issuers successfully checked. Twelve company feeds are configured; six are currently enabled: NVDA, AMD, INTC, MSFT, Alphabet AI via GGLL, and Meta's newsroom. Google's AI blog and Meta's newsroom posts are stored as research news and do not each create a company-event alert. The NVIDIA press-release RSS passed a live poll on October 19, 2026. Six issuer press/news feeds are disabled after HTTP 403 responses, including Bloom Energy's press-release feed; its separate official event calendar is connected and polled every six hours. SEC and publisher coverage remains available for the affected companies. Federal Reserve, BEA and EIA topic feeds and free publisher RSS searches add broader context. Publisher RSS may be delayed or incomplete and is not a complete live news service. The calendar contains upcoming manually confirmed META, BE, and RDDT earnings calls; the Bloom Energy feed independently confirmed the October 22 date without creating a duplicate. This remains a partial calendar. All 16 report calendars are enabled, including your delegated quarterly/sentiment time choices; see RESEARCH.md.

A private configured backup is provided beside the source ZIP. Follow the restore instructions below to transfer your watchlists, rules, calendars, feed configuration and SEC identity to the PC. It includes private contact/report information and must not be published. The shareable source ZIP deliberately excludes this database, keys and credentials.

### Important data behavior

- Daily history excludes today's incomplete bar. It can come from Massive end-of-day data or, when that key is absent, Alpaca consolidated SIP bars for completed sessions. Intraday Alpaca snapshots and minute bars use the selected IEX, delayed SIP, or real-time SIP feed; the interface labels the source and observation time.
- Historical technical alerts use completed daily bars, with threshold-crossing and duplicate suppression; the first history load stays quiet. The optional Alpaca connection evaluates price-crossing and daily-move rules from the selected intraday feed during the session; volume thresholds are evaluated from completed daily history. The 52-week average uses 252 sessions; distance from average and range position remain blank until that history exists. Live-session close-based indicators use the latest snapshot from the selected feed as a provisional current bar and can change before the close. At least 15 closing values are needed for RSI14, 20 for SMA20, 50 for SMA50, and 252 for 52-week readings.
- Automatic move and technical-signal explanations now add substantive ticker-matched publisher excerpts from the surrounding event window, alongside saved issuer/SEC events and broad market context. Headline-only and mismatched-ticker publisher items are excluded, and timing is never presented as proof of causation.
- Volume ratio compares the latest session's volume with the **previous** 20 sessions. Drawdown compares the latest close with the highest close over 20 sessions.
- Historical bars are split-adjusted. Current quantities and cost bases are manual: update them after trades or splits. The app cannot infer past dividends, deposits, sales, or cash flows. It does not calculate a historical portfolio return.
- SEC data supports filings, not a universal breaking-news service. Feeds support only the sources configured. A complete earnings/news calendar is not promised on the free-first setup.
- Filings and releases are shown as source-linked records. Local AI can offer explicitly attributed possible reasoning from source excerpts; it does not establish causation or issue trade calls.
- Event feeds and SEC polls run approximately every five minutes; network time, service uptime, and source publication delay add latency. This is not a safety-critical alert service.

## Share one state across Mac, Windows, and iPhone

Run **one** monitoring service on the Windows Mini PC. All clients connect to that service; do not run separate production databases on each device and expect synchronization.

1. Install Python on the Mini PC and copy this project, including its built `dist/` folder. Create a virtual environment and install `requirements.txt` there.
2. Start `.venv\Scripts\python.exe -m backend.server`. By default it binds only to `127.0.0.1:8766`. If Windows has reserved that port, use `scripts\Open-Folio-Windows.ps1`; it safely selects an available local port and serves the production UI from the same address.
3. Install and sign in to Tailscale on the Mini PC, Mac, and iPhone using your own account. Configure private HTTPS serving on the Mini PC:

   ```text
   tailscale serve --bg http://127.0.0.1:8766
   ```

4. Open the HTTPS address printed by Tailscale on the other devices. Keep this private to your tailnet; do not enable Tailscale Funnel or public port forwarding.
5. Retrieve the access key from `data/access-key.txt` **locally** on the service computer. Enter it in the remote Folio login screen. Do not send the key to other people or save it in source control.
6. In the Tauri desktop app's connection screen, enter the same private HTTPS service address. If the desktop app already uses another server, sign out to reach the connection screen.

Tailscale setup and device enrollment are user/account steps. They were not performed automatically. Source HTTPS checks reject private URLs; the private app address is a separate connection setting.

### iPhone installation and push

Open the private HTTPS URL in Safari, choose **Share → Add to Home Screen**, then launch Folio from that icon. Use Settings → Enable on this device. A manifest and service worker are included. The cached public shell can open offline, but authenticated portfolio data is not cached offline in this version.

Set `VAPID_SUBJECT` on the service to a real contact, e.g. `mailto:you@example.com`, or use the real email in your SEC contact identity. VAPID private keys are generated locally inside `data/`. Notification permission requires your interaction on each device. Quiet hours, read state, and snoozes suppress delivery. Push respects device Focus/sound settings and does not override them. No actual iPhone delivery is claimed until tested on your phone.

### Keep Folio available after closing its window

In the Mac/Windows desktop app, open Settings → Background monitoring and enable **Start Folio when I sign in**. Folio then starts into the tray and hides when you close its window; choose **Quit Folio** from the tray menu to stop it. The desktop client keeps its alert checks scheduled while hidden, though the operating system may throttle background timers. The service itself monitors filings and feeds, so its computer must remain powered on, connected, and awake.

Background launch is optional and off until enabled. Desktop notifications still require permission in Settings and may be limited by Focus or operating-system notification settings. Tray behavior, sign-in launch, and delivery should be verified on each target OS before relying on them.

After checking setup on Windows, register the included at-logon task:

```powershell
.\scripts\register-windows-service.ps1 -PythonExe "$PWD\.venv\Scripts\python.exe"
```

It runs as your signed-in user, restarts after failures, and has no execution time limit. It does not run before user sign-in. The task inherits the environment available to that user; ensure data keys are available there before starting it. Registration was not run from this Mac. Remove it later using Task Scheduler or `Unregister-ScheduledTask -TaskName 'Folio Stock Monitor'`.

## Desktop builds

Install Rust stable and Tauri's platform prerequisites. Mac builds require the Apple toolchain; Windows builds require Microsoft's C++ build tools and WebView2. See [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/).

```sh
pnpm desktop:dev
# On macOS:
pnpm desktop:build --bundles app,dmg
# On Windows:
pnpm desktop:build --bundles nsis
```

The Windows client connects to the installed Windows service. A packaged Mac client starts or reuses the bundled loopback monitor using the Mac's Python 3.11+ installation. Both Mac launchers share the same data directory described in [START-MAC.md](START-MAC.md). A portable Mac ZIP can be created on Windows or Mac after `pnpm build` with `python scripts/package_folio_mac.py --portable-zip ../Folio-Mac.zip`. The desktop workflow can build the universal Mac installer and Windows installer when this project is hosted at a repository root.

## Backup and recovery

With the service running or stopped:

```sh
python3 -m backend.server --backup /path/to/private-backup.sqlite3
```

Automatic daily backups are off by default. Start the service with `FOLIO_AUTO_BACKUP_KEEP=7` (1-60) to write one verified `data/backups/folio-YYYY-MM-DD.sqlite3` per day and keep that many; only files with that exact name are ever deleted. Copy them off the computer too: they sit beside the live database.

`GET /api/export/full` downloads watchlist, holdings, rules, feeds and settings as JSON (never API keys, the access key, sessions or push subscriptions). `POST /api/import/validate` checks such a file and reports problems without importing anything. A removed holding is kept aside and can be restored with `POST /api/positions/restore`.

Optional pieces and why one is missing are listed by `GET /api/capabilities` and in the startup self-check. Holiday-aware market-session state needs the optional `exchange_calendars` package, which is not in `requirements.txt`; without it the session state reads "unavailable". Slow requests (over `FOLIO_SLOW_REQUEST_MS`, default 1000) are logged by route name only to `data/logs/folio.log` (rotated, 1 MB x 3).

Keep backups on encrypted storage with a recovery copy on a separate device. The database and local data files are not encrypted by this application; use BitLocker/FileVault and encrypted backup storage. Restrict access to `data/`, which includes authentication and push credentials.

To restore, stop the service, preserve the existing data directory, then replace `data/folio.sqlite3` with your backup. Remove the old `folio.sqlite3-wal` and `folio.sqlite3-shm` files only while the service is stopped and after preserving them. Retain your VAPID key if you want existing phone subscriptions to continue. Restart and confirm records before resuming notifications. A JSON record export is readable but is not a full recovery backup.

## Verification and seven-day observation

```sh
python3 -m unittest discover -s tests -v   # or: python -m pytest tests -q
pnpm run test:frontend                      # sets TZ=America/New_York itself
pnpm build
python3 scripts/observe.py --days 7
```

Tests cover calculations, missing data, identity/holding validation, source baselines, concurrent/repeated ingestion, rule targeting, RSI reference values, DST quiet hours, reminder deduplication, snoozes, persistence, backups, URL protections, sessions, and local HTTP behavior. Network-provider tests use fixtures and do not claim live account access.

Computer notifications are device-local and use the host WebView notification API. They require notification permission and an open Folio window because this app checks the shared alert inbox while running. The control is independent of Web Push. Permission and UI behavior were checked in the browser build; native notification delivery across packaged macOS and Windows builds still needs an OS-level test.

The observation script records local service health every five minutes in `data/observation.jsonl`. During the seven-day run, review Source health, compare filings with originals, check phone delivery, restart the service once, and verify both clients agree. Health pings alone do not prove complete market coverage. A seven-day production observation cannot be completed during the initial build session.

See `STATUS.md` for the actual validation results and outstanding release checks.

## Current boundaries

Personal USD monitoring only. No broker sync, options chains, broker-accurate margin or liquidation calculations, order routing, trade recommendations, live X ingestion, native phone widgets, a complete automatic earnings calendar (only issuers with an official calendar source are polled: AMD, AMZN, AVGO, BE, META, MSFT, NBIS, NVDA, PLTR and RDDT, plus the BEA, BLS and FOMC schedules), or historical portfolio performance. Local source-grounded AI and manual Following imports are described in RESEARCH.md. This first release intentionally does not execute the larger report's later phases.

## Reference documentation

- [Architecture](docs/ARCHITECTURE.md): data flow, tables, API, build outputs
- [Development](docs/DEVELOPMENT.md): setup, tests, verification, dark theme, multi-agent workflow
- [Massive daily bars](https://massive.com/docs/rest/stocks/aggregates/custom-bars)
- [SEC public APIs](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
- [Tailscale private HTTPS](https://tailscale.com/docs/features/tailscale-serve)
- [Apple Home Screen Web Push](https://webkit.org/blog/13878/)

This application has no recurring AI API usage. No third-party subscription was purchased and no credentials were invented.

## Semi-live price setup — November 16, 2026

Folio's source includes free real-time IEX snapshots (one exchange, about every 15 seconds), historical SIP bars delayed at least 16 minutes for accounts with SIP-history access, and real-time SIP when the account has the required paid plan. Alpaca says historical SIP queries ending at least 15 minutes ago do not require the paid real-time subscription, but Paper Only accounts are entitled to IEX only. Enter Alpaca API keys privately in Settings → Market data; the app does not place orders. The existing runtime has no keys; verify its process and database before any restart.

Folio also supports Massive's batched 15-minute-delayed consolidated stock snapshots with the existing Massive API key. Massive Stocks Starter currently costs $29/month; Massive Basic is end-of-day only. For Alpaca historical SIP, an account with SIP-history access may query bars at least 15 minutes old without the paid real-time plan; Paper Only accounts remain IEX-only. Folio's daily-history request falls back to IEX if SIP is denied. No credentials or subscription were added. See [Massive snapshots](https://massive.com/docs/rest/stocks/snapshots/full-market-snapshot), [Massive pricing](https://massive.com/pricing), and [Alpaca Paper Only limits](https://docs.alpaca.markets/us/docs/paper-trading).

## NIST technical-topic feeds — November 16, 2026

Folio seeds five official NIST RSS topic feeds—Electronics, Information Technology, Cybersecurity, Standards, and Cybersecurity Insights—through its existing user-managed research-feed registry. NIST lists them in its [official RSS directory](https://www.nist.gov/coo/nist-rss-feeds). The current project database already has two of the feeds enabled under custom labels; the startup seeder preserves those records and adds only missing, unsuppressed feeds. The existing collector handles polling and backoff, so this adds no service or polling loop. Feed-linked company mentions are research context and do not trigger issuer alerts. The active app has not safely loaded the new seeder yet because its port 8766 process and DB path remain unidentified.

## NVIDIA Developer Blog feed — November 21, 2026

Folio also seeds NVIDIA's official Developer Blog Atom feed, which covers developer products, technical tutorials, and AI/computing infrastructure. It uses the same topic-feed collector, existing source pause/suppression settings, URL deduplication, and company matching. General feed ingestion creates research evidence only; a ticker match does not create an issuer alert or AI job. NVIDIA's [official RSS directory](https://www.nvidia.com/en-us/about-nvidia/rss/) says individual use is for information only and is restricted to non-commercial use. Keep this feed and its content in this private personal app; do not redistribute it. TinyFish retrieved the feed successfully as Atom XML (canonical redirect to `/blog/feed/`), but Folio's local monitor could not be reached in this pass, so the new source is configured in code and awaits the next safe monitor start to poll.

## Free consolidated price route — November 16, 2026

The existing Alpaca connector can provide free, full-market historical SIP bars with roughly 16 minutes of delay only for accounts that have SIP-history access. Alpaca's [official market-data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq) says requests ending at least 15 minutes ago do not require the paid real-time subscription; its [Paper Only rules](https://docs.alpaca.markets/us/docs/paper-trading) limit those accounts to IEX. Free live IEX snapshots refresh about every 15 seconds from one exchange. Full real-time consolidated SIP remains paid. The price selector and analysis guidance now explain these choices accurately. npm run build passed; no tests were run.

To activate prices, create/sign in to a free Alpaca account, generate API keys, and enter them only in Folio Settings → Market data. No account or keys were created here. Windows currently does not see D: and no Folio listener is available on the expected local ports, so no quote has been verified and this source update is not active in a running monitor. Do not start a second service or model while that remains unresolved. No external code or package was added; I checked Alpaca's official API docs and reused Folio's existing provider and history endpoint.

## Antigravity price and workstation integration — November 21, 2026

**Latest prices** in Overview and Watchlists shows the provider, observation time in Eastern Time, delay, and dated daily closes when available. Choose a ticker to open its details. Price changes flash only on successive observations from the same feed on the same market date. The strip scrolls manually, and quote animations respect reduced motion.

Company detail adds the provider's session range position and opening gap, a chart of saved minute closes, and a volume-weighted average of the saved closes. This uses the available completed minute samples for the quote date and feed. It may cover only part of the session. **Set price alert** opens the existing rule form with the company selected.

The monitor checks Alpaca IEX or real-time SIP independently of news and filings, targeting one poll every 15 seconds when connected. Delayed SIP and Massive delayed snapshots target one poll per minute. HTTP 429 waits at least one minute and honors a longer Retry-After value in seconds. Access denials pause price polling for five minutes or until the connection changes. Folio uses documented market data APIs, including [Alpaca Market Data](https://docs.alpaca.markets/us/docs/about-market-data-api). The Antigravity daemon used Yahoo and Nasdaq website endpoints. Those were omitted because supported programmatic access for this use was not established. See [Nasdaq’s terms](https://www.nasdaq.com/legal).

Portfolio includes a 5%, 10%, and 20% drop scenario for priced holdings. Financials adds operating, net, and free cash flow margins. Missing inputs remain blank and the denominator must be positive reported USD revenue for the same period.

## Top-of-book quote context — December 5, 2026

For the Alpaca IEX/SIP snapshot feeds, Folio now saves the best bid and ask, displayed size, venue codes, and the quote's own provider timestamp from the existing snapshot response. Company detail shows the spread in dollars and as a share of midpoint; the shared company hover preview shows the same quote across the price tape, company lists, and Market screen. Old quote timestamps are labeled, and older databases receive nullable columns without changing existing prices.

This is best bid/ask context, not a full order book or market depth. Feeds that do not return a timestamped two-sided quote show it as unavailable. Folio reuses its existing batched request to Alpaca's [stock snapshots endpoint](https://docs.alpaca.markets/us/reference/stocksnapshots-1); it adds no second quote poller or market-data package. The change takes effect when the updated monitor opens the database.

## Optional Alpaca live stream — December 6, 2026

When Alpaca is selected and connected in Settings → Market data, Folio can also consume its authenticated stock WebSocket for trades, quotes, and minute bars. The existing REST snapshot collector remains active as fallback and covers symbols outside the stream's plan limit. Basic IEX accounts stream up to 30 prioritized active symbols; broader SIP access depends on the Alpaca account. Folio rechecks the prioritized symbols once a minute, persists at most one combined update per symbol per second, and uses the existing price and alert pipeline. Overview reports whether the stream is receiving updates or snapshots are carrying coverage.

This is an optional market-data connection, not brokerage order access. It has not been verified against an active Folio service or connected Alpaca account in this build pass. The implementation uses the official `alpaca-py` SDK (`0.45.0`, Apache-2.0); see `THIRD-PARTY-NOTICES.md` and `backend/alpaca_stream.py`.


## News pipeline and system health — December 5, 2026

Settings → Data & privacy now brings worker states, source-group counts, SearXNG/GDELT/Google News check schedules, public-page reader and AI queue states, queue age, recent completion/error totals, and storage reserves into one operations view. It refreshes every 30 seconds while the panel is open and the page is visible. The copied health object contains aggregate diagnostics only; source-provider messages shown on screen are not included. These readings describe saved status and queue activity, not full source coverage, article completeness, or analysis quality.

## Same-session Market Pulse charts

The Technicals → Market Pulse heatmap now displays an intraday close sparkline beside each tracked ticker when Folio has same-session minute bars. It refreshes while open and can be refreshed manually. The existing chart endpoint returns up to 80 sampled close points per ticker for this grid; symbols without compatible saved bars remain explicitly unavailable. This view uses the currently configured price feed and does not enable or fetch a new provider.
