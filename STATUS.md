# December 14, 2026 — Batch 5: 61 features, 74 improvements (PR 5)

- **Technicals:** new trend and range table (relative strength vs SPY, 20/50/200-day averages, 52-week position, ATR, correlation/beta, up days, day shape) with sort, search and CSV; gap fills, average crossings, monthly returns, sector funds and session VWAP from saved bars; keyboard zoom on the chart (+/-).
- **Portfolio:** "Holdings in detail" (realized vs unrealized from recorded trades, fees, held since, 30-day weight drift, month leaders, close-as-of dates, cash share, changes since last visit, CSV). Money totals are summed in cents; no more "-$0.00".
- **Alerts:** "Alert patterns" (by hour and weekday, most repeated, unread backlog, typical time to read, quiet rules, snooze a ticker's unread alerts).
- **News / Events:** saved news per company with sparklines, headline search with highlights, news by hour, filings by form, untracked tickers with quick-add (saved as unverified), report-to-report diff, notes export, watchlist groups, display-settings file; earnings countdown, past earnings, 7/14/30-day agenda with copy and CSV. Filing dates no longer show a day early with an invented 8:00 PM.
- **App-wide:** offline/unreachable banner, slow-request bar, "Folio was updated, reload" notice, page-error log with copyable support details (Alt+Shift+D), clock check, Back/Forward between sections, blocked-storage notice. API calls time out with plain messages, share duplicate GETs, retry GETs on network errors, and reuse ETag answers. Main bundle 600 kB → 349 kB.
- **Service:** indexes for the price-bar and sample prunes and the unread count; bulk alert marking in one transaction; bounded calendar and upcoming-event reads; New York dates for value history and monthly returns; gzip + ETag for the screen files; HEAD for static files; `/api/diagnostics/integrity` (quick_check); cash `?limit=`; more ETag routes.
- **Portable copy:** `pnpm package:portable:mac` / `pnpm package:portable:windows` (see docs/MAKE-A-COPY.md); CI builds both.
- **Review fixes:** portfolio CSV keeps losses as numbers; quick-add can no longer overwrite a tracked company (uses the CSV import, which skips existing tickers); a failed HEAD request no longer sends a body on a kept-alive connection; "This month so far" only covers the current New York month; cost-basis price dates use the New York session; the display-settings file no longer carries the concentration limit or compare list; alert patterns refresh after a snooze; panel padding, pressed chips, sort arrows, readable hour labels and dark bar contrast fixed; banners no longer cover the mobile top bar.
- **Checked:** Python 820 passed, Node 552 passed, type check, build, UI audit 120 screens clean; each new panel looked at with TEST data at 380 dark and 1280 light. Not checked: portable copies on a real Mac/PC, the update/clock/storage notices in a real browser, Brave on the real Folio.

# December 11, 2026 — Batch 4: four small fixes

- **Settings:** the section tabs now move with the arrow, Home and End keys; the connections panel is titled "Connected sources" so it no longer shares its name with the "Source health" panel in the same tab.
- **Updates:** the "Tracked companies" card opens Watchlists (it opened News).
- **News:** the disabled "Analyze shown" button says why (AI off, nothing with enough saved text, or an analysis already running).
# December 13, 2026 — Target weights and drift (Portfolio)

- **Portfolio:** "Target weights" lets you set your own target share per holding (`POST /api/portfolio/target-weights`, remove with `DELETE /api/portfolio/target-weights/SYMBOL`) and shows each holding's weight, its target and the distance in percentage points, worded "over target" / "under target". Names with no target and targets on names you do not hold are listed too; targets cannot add up to more than 100%.
- **Additive:** new table `portfolio_target_weights` (`IF NOT EXISTS`), separate from the maximum-weight alerts, which are untouched. Reading is `GET /api/portfolio/target-weights`.
- **Deliberately not there:** no amounts, no instructions, no alerts. The panel only reports distance from a target you chose. Weights use each holding's newest saved close; when the closes are from different dates the panel names the dates, and a held name with no saved close hides the weights and says so. Cash and anything not entered in Folio are left out.
- **Checked:** 7 backend tests (hand-computed +10 / −5 / −10 point drift and ordering, update-in-place, total cap, bad input, delete leaves weight alerts alone, every empty reason, sign-in required over HTTP) and 2 node tests; panel looked at with the audit's labelled TEST holdings at 1280 and 380, light and dark.
- **Not checked:** your real targets and holdings.

# December 13, 2026 — Your return vs SPY: time-weighted and money-weighted (Portfolio)

- **Portfolio:** "Your return vs SPY" (`GET /api/portfolio/real-return`) shows your time-weighted return (ignores when you added or took out money), your money-weighted return (counts it) and SPY's price change over the same dates, built only from the trades and cash entries recorded in Folio and saved closes.
- **What counts as money moving in or out:** deposits, withdrawals and positions you opened (valued at that day's close). Buys, sells, dividends, interest and fees stay inside the portfolio. Value on a date is shares held at the end of it times the saved close, plus tracked cash.
- **When it refuses (and says why):** no trade or cash record yet; a recorded buy/sell with no matching cash entry; any manual quantity adjustment since tracking began (adjustments are stored without a direction, so they cannot be placed); an opened position with no saved close on its date; SPY or the closes too thin. A date where any held name has no saved close is skipped and the sub-period spans it, with the count shown.
- **Checked:** 7 backend tests (hand-computed 21% time-weighted and 10%-a-year money-weighted example, flow on a skipped date, mid-period deposit giving 15.5%, skipped close, every refusal) and 2 node tests; panel looked at with a labelled sample ledger at 1280 and 380, light and dark; the audit saw the refusal state.
- **Not checked:** your real ledger. Because manual holding edits are stored as adjustments, a ledger that has any since tracking began will show the refusal until a clean window exists. Dates use the UTC day of each entry. Reversed cash entries are treated like any other entry (their balance effect nets out).

# December 13, 2026 — Dividend calendar and split check (Portfolio)

- **Portfolio:** "Dividends and splits" (`GET /api/dividend-calendar`) lists declared dividends coming up in the next four months for what you hold, with the expected cash (per-share amount times the shares you hold today), the last three months with a note saying whether a dividend in your own cash record sits near the pay date, and any split in the last four months with a check of the saved closes either side of it.
- **New fetch, existing key:** Massive `/stocks/v1/dividends` and `/stocks/v1/splits` for held tickers, one request per turn on every fourth turn of the shared 13-second price/news gate, refreshed every 20 hours. It uses the Massive key Folio already has; with no key the panel says nothing is saved. New table `corporate_actions` (`IF NOT EXISTS`); nothing existing is changed and no cash row or position is ever written.
- **Split check:** a one-day move in the saved closes close to the split ratio is flagged "may not be adjusted"; missing closes say so.
- **Checked:** 7 backend tests with mocked HTTP (one request per call, no key means none, failures recorded and not retried at once, expected amounts, cash-record match without writing, split flagged / fine / no prices) and 2 node tests; panel looked at with labelled sample data at 1280 and 380, light and dark.
- **Not checked:** a live Massive response. Endpoint paths, `sort=` parameter and field names (`ex_dividend_date`, `cash_amount`, `pay_date`, `execution_date`, `split_from`, `split_to`) were taken from Massive's published docs (the older `/v3/reference` ones are deprecated) but never called, and the key's plan may not include these endpoints; a mismatch would show as a source error, not wrong numbers. Stock dividends (ratio within 0.3 of 1) are listed but not checked against closes. The audit seed has no holdings with dividends, so the audit saw the hidden state only.

# December 13, 2026 — Leveraged fund drift table (Technicals)

- **Technicals:** "Leveraged funds vs their stock" (`GET /api/leveraged-drift`) lists each watched, verified leveraged fund beside its stock for 1 month, 3 months and 1 year: the fund's change, the stated multiple times the stock's change, the gap in points, and a compounded daily-reset model for comparison.
- **Multiples** are read from the official fund names Folio already holds (for example "2x"); funds with no multiple in the name (BNKU, SGOV) and unverified funds are left out. Pairs come from the existing fund-to-stock map.
- **Never filled in:** only dates saved for both fund and stock are used; a pair with mismatched sessions, a gap between sessions, or too little history shows the reason instead of a number.
- **Checked:** 5 backend tests (hand-computed simple and compounded figures, mismatched sessions, missing prices, omissions), 2 node tests; panel looked at with labelled sample MU/MULL/AMZU data at 1280 and 380, light and dark, no sideways overflow.
- **Not checked:** real prices. The audit seed has no leveraged funds, so the audit only saw the hidden (empty) state.

# December 13, 2026 — Theme baskets vs SPY and SMH (Technicals)

- **Technicals:** "Theme baskets vs SPY and SMH" (`GET /api/theme-baskets`) treats each of your own groups with two or more watched, verified companies as an equal-weight basket and shows its change over 1 week, 1 month, 3 months and 1 year beside SPY and SMH, with the gap to SPY and the best and weakest names for the period you pick.
- **Your groups are the baskets:** nothing is seeded or stored; editing a group changes its basket, and a name you move out of a group leaves it. No theme list is hard-coded.
- **Dates:** the end is SPY's newest saved session; the start is the newest SPY session at least 7, 30, 91 or 365 days earlier. A member with no saved close on both dates is skipped and named, never filled in; a basket needs two priced members for a period, otherwise it says why. SMH and SPY already ride the daily-history queue, so there is no new fetch.
- **Checked:** 4 backend tests (hand-computed equal-weight return, contributor points add up, skipped member, windows, missing SPY, bad query) and 2 node tests; full suites and UI audit below (the audit seed has SPY and one three-name group, no SMH, so SMH shows dashes).
- **Not checked:** real watchlist groups or real prices. Groups such as leveraged funds become baskets too; the panel does not judge which groups are themes.

# December 13, 2026 — Five years of annual SEC fundamentals (Financials)

- **Financials:** a new "Five-year business quality" panel (`GET /api/financials-annual?symbol=NVDA`) shows up to five fiscal years from annual reports (10-K): revenue and its growth, gross margin, operating margin, free cash flow and its margin, capex share of revenue, share count change, stock-based pay share of revenue, with a small bar trend per measure.
- **New tags read from the SEC data Folio already downloads:** GrossProfit, ShareBasedCompensation (or AllocatedShareBasedCompensationExpense) and WeightedAverageNumberOfDilutedSharesOutstanding. No new request or source. They appear after the next daily SEC check; until then those rows show a dash.
- **Rules:** a missing tag is a dash and is listed under the table, never computed from other tags. Every ratio uses the same fiscal year's own facts; growth and share change compare with the year about 12 months earlier and are blank across a skipped year. Free cash flow is operating cash flow minus capital expenditures of the same year (blank if either is missing or capex is negative). A later 10-K/A for the same year replaces the earlier figure. A share-count change of 40% or more is starred as more likely a split than dilution (older years in a filing are not always restated).
- **Checked:** 5 backend tests and 3 node tests; panel looked at with labelled test facts at 1280 and 380 in both themes (no sideways overflow); full suites and UI audit below.
- **Not checked:** real SEC filings (the audit seed has no SEC facts, so the audit saw the panel's hidden state only); fiscal-year edge cases such as 52/53-week years that end on different dates for different tags.

# December 13, 2026 — Daily after-close snapshot file (Settings)

- **Settings → Daily snapshot file:** a switch (off by default), an absolute folder path, a Write now button and the last result (also in Service status as "Daily snapshot"). Once per closed session (45 minutes after the XNYS close, early closes included) Folio writes `folio-snapshot-YYYY-MM-DD.json` and `.md` plus `folio-snapshot-latest.json` and `.md`, written atomically.
- **What is in it:** for each watched, verified name: latest saved close, change from the previous saved close (only when the two are at most 4 days apart), volume vs the average of its previous 20 saved sessions (needs 10), a 20/60/250-session new high or low, the source of the bar, and whether the close is behind the session. Plus events dated in the next 14 days, SEC filings published in the last 3 days (insider Forms 3/4/5 left out), and names with no saved close listed apart. No quantities or cost basis, only a held flag.
- **Safety:** reads saved data only, no network calls, nothing filled in. The folder must be absolute and outside Folio's own data folder. The two new settings are not written at startup: an older install reads them as off/empty until you save them (`/api/daily-snapshot`, `POST /api/daily-snapshot/run`).
- **Checked:** 8 backend tests (rows, gaps, events/filings windows, files, once per session, unwritable folder, older installs, session clock) and 3 node tests; full suites and UI audit below.
- **Not checked:** no real prices or real watchlist; no Google Drive account chosen or connected (the folder is whatever local path you give it, so a synced Drive folder works); the Stocks reports are not changed to read the file yet.

# December 13, 2026 — Batch 3 check: one overflow fixed, DNS failure no longer a 500

- **Full run on batch 3:** pytest 794 passed / 2 skipped, node tests pass, type check and build pass, 1280/380 audit in both themes.
- **Fixed:** at 380px the price tape's empty state ("Connect prices") pushed every screen 9px sideways; the tape now wraps on narrow screens.
- **Fixed:** adding a source whose host cannot be looked up returned a 500 "could not save"; the POST handler now answers 400 (test added). The shared lookup helper is unchanged so the feed poller still retries it as a network failure.
- **Not verified:** the audit's seed step needs `example.com` to resolve; this sandbox has no DNS, so it was mapped in the hosts file for the run. No real prices or holdings.

# December 11, 2026 — Batch 2 polish and the Windows copy merged in

- **Windows copy brought in:** the Folio from the Windows PC (Market-screen time-of-day volume and market-cap map, hourly moves, live Alpaca updates, portfolio imports, trades, cash and risk limits, diagnostics, publisher coverage, VWAP on the intraday chart, the guarded Windows launcher) is merged with this branch's work. Where both changed the same code, both are kept.
- **Batch 2 (29 polish changes, PR 2):** alerts link to the rule that fired them, watchlist "has a price reading" screen, News/Events times in the settings timezone, arrow-key tabs, tabs that wrap at 380px, Settings layout no longer squeezed into one narrow column, readable small text.
- **Market screen:** the time-of-day volume and market-cap map also appear in the Movers view and the wall display.
- **Dark theme:** the imported Diagnostics and After-hours styles had rules written for the removed invert filter (bright boxes in dark mode); those are gone and the generated dark twin applies. Small grey text in Diagnostics and publisher coverage is darker.
- **Alerts:** the 15-minute volume pace rule has a name and a × unit like the other volume rule.
- **Tests:** raw-socket server tests send `Connection: close` (the service now keeps connections open). `/api/diagnostics` returns the support-summary fields next to the worker and storage details.
- **Market screen, from your screenshot:** the time-of-day volume chart is shorter (170 instead of 230 units tall) and hides its legend while it has nothing to draw; the market-cap map collapses to its explanation (no filters or legend) when there are no estimates (292 to 192px at 1280, 559 to 371px at 380); winners, losers, pinned and most-active tile rows fade at the right edge while more tiles are out of view.
- **Fixes from the data-integrity review of the Windows code:** importing holdings from a Folio export or old database now records them in the portfolio activity ledger (before, a later trade or split on an imported holding was refused as "differs from its activity history"); the first live write of a new session no longer uses an older print as the previous close (the saved daily close is used instead); a live quote without volume keeps the saved bar's volume instead of showing 0, and without a previous close the old day change is cleared instead of sitting beside the new price.
- **Not verified:** the installers and Windows launcher were not run on a Windows PC here; the three `hooks.test.mjs` protect-data tests fail only when the repo sits under /tmp.

# December 10, 2026 — Batch 1: page contents, watchlist breadth, tidier panels

- **On this page:** Portfolio and Technicals open with a jump list of their panels (collapsed on phones).
- **Technicals:** new **Watchlist breadth** panel (`GET /api/breadth`): how many watched companies closed up or down on their latest back-to-back session, how many are above their 50-session average, and how many are at a 20-session high or low, each with the companies behind it. The readings table gains a "Show companies" filter (all, with 20+ sessions, still building history).
- **Method notes:** ten analysis panels now show a one-line summary and keep their full method and caveats under "How this is worked out".
- **Portfolio:** the "Share of change, pts" header no longer wraps to four lines, Month by month headers line up, holding names use the full column, and Month by month shows a loading line instead of popping in.
- **Overview:** the chart opens on a held or watched company with a saved price when NVDA has none; intraday empty cells stay on one line; long unbroken headlines wrap inside their card.
- **Tooling:** `verify.mjs --serve` keeps the isolated service with TEST data running for a look in a browser.

# December 10, 2026 — New highs and lows, up and down sessions by holding

- Technicals: **New highs and lows** lists watched companies whose latest saved close is above (or below) every other close in their last 20, 60 or 250 saved sessions, under the longest of those, with the previous high or low and its date (`GET /api/extremes`). Sessions with no saved close are not counted or filled in.
- Portfolio: **Up and down sessions by holding** counts each holding's up, down and unchanged sessions over the past year, with the average move each way and the best and worst session (`GET /api/portfolio/up-down`). Only changes between back-to-back saved sessions count.
- Read-only, no schema change, no new dependency. Not checked against real holdings or real prices.

# December 7, 2026 — Opening gaps and biggest moves skip missing sessions

- **Opening gaps**, **Biggest single-session moves** and **How your holdings move with SPY** no longer count a change across a missing weekday as one session: when any symbol has a saved session date between the two bars (or they are more than 4 calendar days apart), the change is skipped. Same rule as the two new panels below. A weekday with no saved bar for any symbol still can't be told from a holiday.

# December 7, 2026 — Your holdings' biggest days, how jumpy each company is now

- Portfolio: **Your holdings' biggest days** lists the five largest rises and falls in the value of today's quantities over the past year, with SPY over the same two dates (— when either SPY close is missing). A change counts only between back-to-back sessions where every holding has a close; a session date saved for any symbol in between, or more than 4 calendar days, breaks it.
- Technicals: **How jumpy each company is now** compares each watched company's typical daily move (standard deviation of its last 20 unbroken daily changes) with the same reading over its past year: now, usual (median), past-year low to high, and the share of readings below now. Companies with fewer than 120 readings or closes more than 4 days behind are left out.
- Both read saved closes only and fill nothing in. Checked: pytest, node tests, type check, build, 1280/380 audit in both themes. Not checked against real holdings or real prices.

# December 7, 2026 — Unusually wide sessions, how holdings move with SPY, gap sources

- **Technicals:** "Unusually wide sessions" ranks watched companies by their latest saved session's high-to-low range against their own average over up to 20 earlier sessions (`GET /api/ranges`). Bars with no recorded high and low are skipped; at least 15 earlier sessions are needed.
- **Portfolio:** "How your holdings move with SPY" shows each holding's beta to SPY and correlation with it over the last year of saved closes (`GET /api/portfolio/sensitivity`), from returns between consecutive shared sessions at most 4 days apart. Fewer than 60 such sessions shows "—". Describes the past only; not a forecast.
- **Opening gaps:** each row now names the price feed its bars came from, and dates no longer wrap at their hyphens.
- Read-only; no schema change, new data source or dependency. Full suites and UI audit below. Not seen with real price history.

# December 5, 2026 — Opening gaps, biggest single-session moves, month by month

- **Technicals:** "Opening gaps" lists watched companies whose latest saved session opened furthest from the previous saved close (`GET /api/gaps`), with how the session went after the open. Bars with no recorded open (open, high, low and close all equal) and sessions more than 5 days apart are skipped.
- **Technicals:** "Biggest single-session moves" lists the largest rises and falls from one saved close to the next over the last year (`GET /api/big-moves`). Closes are as the price source adjusted them, so a split it has not adjusted would show as a large move; sessions more than 5 days apart are skipped.
- **Portfolio:** "Month by month" shows each calendar month's change for today's holdings and for SPY on the same saved closes (`GET /api/portfolio/monthly`). A month with no close in the month before starts at its first shared close and is marked. Today's share counts, so not a record of past performance.
- Read-only; no schema change, new data source or dependency. Built by three agents in parallel; full suites and UI audit below. Not seen with real price history.

# December 5, 2026 — What each holding added to the change

- **Portfolio:** the per-holding table in "Your holdings vs SPY" gains an "Adds to total, points" column: each holding's value change over the shared dates as a share of the portfolio's first value, so the column adds up to the portfolio's change. Rows are now ordered by that contribution. Same saved closes and today's share counts as before; "—" when an older service sends no figure. No new data, schema or dependency.
- Checked: 5 backend tests (the rows add up to the total) and 5 node tests; full suites and UI audit below. Not seen with real holdings.

# December 5, 2026 — Each holding vs SPY

- **Portfolio:** the "Your holdings vs SPY" panel now lists each holding's change over the same first and last dates as the totals, with its gap to SPY in percentage points (shown when you hold two or more). Rows come only from saved closes on those two dates, which every holding has by construction; nothing is filled in.
- **Largest fall:** the same panel shows the largest peak-to-trough fall for your holdings and for SPY between the shared closes in the range. Only those closes count, so a fall inside a gap is not seen.
- **Audit:** the verify script now also seeds labelled test SPY closes in its temporary data folder, so the panel and table are seen populated.
- Checked: 5 backend and 5 node tests; full suites and UI audit below. Not seen with real holdings or real SPY history.

# December 5, 2026 — Your holdings vs SPY

- **Portfolio:** a new panel compares the price change of your current holdings with SPY over 1 month, 3 months or 1 year (`GET /api/portfolio/vs-benchmark`). Both numbers cover the same dates: the first and last dates in the range where every holding and SPY have a saved close. Closes are as your price source adjusts them (Alpaca: dividends and splits; Massive: splits only) and at today's share counts, as the panel says; it is not a record of past performance. Missing data shows a reason, never a number.
- **Daily prices:** SPY now rides the existing paced daily-history queue after your own tickers and the sector funds, from the provider you already use. No new data source, schema change or dependency.
- Checked: 3 backend tests (same-date window, reasons, validation and route) and 3 node tests; full suites and UI audit below. Not seen with real holdings or real SPY history.

# December 5, 2026 — Deepest falls in the last year

- **Technicals:** a new panel lists the watched companies with the largest peak-to-trough fall in their saved daily closes over the last year (`GET /api/drawdowns`), with the peak and trough dates and closes, and where the latest close stands against the year's high. Needs at least 60 saved closes; a company whose newest bar is older than the newest of all is left out; missing sessions are not filled in (the panel says a fall inside a gap can be missed). Nothing on an old service. Read-only; no schema change or dependency; no advice wording.
- Checked: 5 backend tests (fall and peak, rise-only, short/stale/unwatched, bad closes, limit and route) and 3 node tests; full suites and UI audit below. Not seen with real price history.

# December 5, 2026 — What moved your portfolio today

- **Portfolio:** a new panel ranks held positions by how many dollars they moved the portfolio today, with each move as "pts" of the portfolio's value before today and a priced-holdings total. Holdings with no price change yet are counted and left out (pts are then not shown), never guessed. Sold and archived names are ignored. Uses only the quotes and positions already in the snapshot; no new data, schema or dependency.
- Came from a short research pass on what popular trackers offer (Stock Events, Sharesight, Yahoo Finance, Delta, Simply Wall St). A dividend income screen ranked first but needs a dividend feed that is not confirmed free, so it is not built.
- Checked: node tests for the ranking, points and missing-price handling; full suites and UI audit below. Not seen with real holdings.

# December 5, 2026 — Volume vs average, close streaks, coverage gaps

- **Technicals:** "Volume vs 20-session average" ranks watched companies by the latest session's volume over its 20-session average (highest or lowest first; "—" when the ratio is missing). "Close streaks" lists companies with 2 or more higher or lower closes in a row (`GET /api/streaks`); only companies whose newest bar is the newest of all are listed, so a stale series is never shown as current.
- **Events:** "Coverage gaps" lists watched companies with no saved news or filings in 7, 14, 30 or 90 days, or none at all (`GET /api/coverage/quiet`). Scheduled calendar items and earnings dates do not count as news. It is a coverage view, not a signal.
- Read-only, no schema change, no new dependency. Streaks and Coverage gaps show nothing on an old service.
- Checked: new backend tests (7 + 3) and node tests (5 + 4 + 2); full suites and UI audit below. Not seen with real price history.

# December 5, 2026 — Settings, search and backup fixes

- **Settings:** saving General preferences no longer reverts a price feed you just saved on the Market data tab (the form posted a stale copy of every setting). Quiet hours reject non-ASCII digits; the SEC contact identity must be printable latin-1 text (a CJK name or a NUL saved fine but made every SEC request fail).
- **Import:** an import that changes the price feed now clears cached quotes and resets the live collector, the same as saving the feed by hand.
- **Search:** ticker, event and alert search matches non-ASCII letters in any case (`NESTLÉ` finds "Nestlé"); `%` and `_` are plain characters.
- **Backups:** a future-dated `folio-YYYYMMDD` file no longer pushes real backups out of the 7 kept.
- Checked: new `tests/test_settings_audit.py` (fails without the fixes). The Settings form change is type-checked and in the UI audit, but not clicked through with a real feed change.

# December 5, 2026 — Mute a company for a few days

- Alerts by company now has a "Mute for" choice (until I unmute / 1 day / 7 days / 30 days). A timed mute ends by itself and the Muted list shows "AAPL until Dec 12". Muting again with another choice changes the end.
- **Service:** `POST /api/alert-mutes` takes an optional whole number `days` (1-365). New nullable column `alert_mutes.until` (additive; added only when missing). Timed mutes are not exported, because they are short-lived; permanent mutes still are.
- Checked: pytest 646+ and node tests, tsc; a test covers bad `days`, ending, export and re-muting. Not checked: the control with a real timed mute on screen beyond the audit's presence check.

# December 5, 2026 — CSV and holdings input fixes

- **Technicals CSV:** the column titles "+DI 14" and "-DI 14" no longer get a stray apostrophe (the formula guard now covers data cells only; a company name starting with + or - is still guarded).
- **Watchlist CSV import:** a file starting with a byte-order mark (Folio's own CSV export does) is read correctly through the service instead of failing on the first header.
- **Tickers:** non-ASCII letters are refused instead of case-folding into another ticker (`ß` became `SS`, `ſ` became `S`) in CSV import, adding a ticker and saving a holding.
- **Holdings:** a share count below 0.000001, or a text like `1e-400` that rounds to 0, is refused. Before, `1e-400` silently removed the holding and 1e-9 saved a holding that showed as 0 shares. An explicit 0 still removes it.
- Checked: pytest 646 passed, node 417 pass, tsc clean; a test for each. Left alone: the delimiter guess counting characters inside quotes on a headerless file (rare), and download filenames using the UTC date. No screen change, so no UI audit.

# December 5, 2026 — "Rules that fired" panel, alerts-by-rule endpoint and alerts guide

- **Rules that fired (Alerts):** a panel under "Alerts by company" listing, for the last 30 days, each rule that raised alerts, how many, and when last. It only counts alerts where one rule is known (see the entry below), so filings, news and reminders are not in it; the panel says so. It hides itself on an older service.
- **Service:** `GET /api/alerts/by-rule?days=30` (read-only, 1-365 days) returns `{days, rules:[{rule_id, rule_text, count, latest_at}]}`.
- **Docs:** new `docs/ALERTS.md` explains where alerts come from, rules, the mute/cooldown/duplicate order, `alert_sources`, read/snooze, push, what export/import carries, and known limits. Written from the code by one agent; I spot-checked it.
- Built with /team: three agents (backend, panel, docs) on separate branches, merged without conflicts.
- Checked: pytest 644 passed, node 416 pass, tsc clean. Not checked: the panel with real rule-raised alerts (audit data has none, so it shows its empty line).

# December 5, 2026 — Alerts say which rule raised them

- An alert now shows "Rule: price above 101 · NVDA" in its header when exactly one of your rules raised it. This was the "rule that fired" view listed as not built.
- **When it shows:** live price crossings, and daily-close crossings where one rule matched. Alerts from filings, news, calendar reminders and older saved alerts show nothing, because Folio does not know which rule it was and will not guess. Several rules crossing at once also show nothing.
- **How:** new table `alert_sources` (additive); the text is saved when the alert is made, so it stays right if the rule is later edited or deleted. The alert tables themselves are unchanged.
- Checked: pytest and node tests (live-crossing test and a direct test), tsc. Not checked: on screen with real alerts (audit data has no rule-raised alerts).

# December 5, 2026 — Muted companies travel with the export

- Export files now include the muted companies (`alert_mutes`). Importing adds mutes for tickers on this monitor, reports the rest as skipped, and never un-mutes a company that is already muted here. A preview writes nothing and says how many would be muted.
- Checked: pytest and node tests (a round-trip test for export, preview, import and a bad value), tsc. Not included: reading mutes from an old database file; no screen change, so no UI audit.

# December 5, 2026 — Mute a company's alerts

- **New:** on Alerts, "Alerts by company" has a Mute / Unmute button per company, and a "Muted" list below it. While a company is muted Folio creates no new alerts for it (rule crossings, filings, news, company events). Alerts already saved stay, and unmuting lets new ones through again. This was the "per-company mute" listed as not built earlier.
- **How:** new table `alert_mutes` (additive, `IF NOT EXISTS`), `GET/POST /api/alert-mutes`. Only tracked tickers can be muted. Against an older service the buttons stay hidden.
- Checked: pytest 636 passed (new test for mute, unmute and unknown ticker), tsc clean. Not included: mutes are not part of the data export/import yet; a muted company's missed alerts are not queued for later.

# December 5, 2026 — Report times and alert thresholds accept plain digits only

- **Scheduled reports:** a time typed with non-ASCII digits (e.g. `1١:00`) used to pass validation and made a second slot key for the same clock time, so the same report could run twice. Times now take 0-9 only.
- **Alert rules:** a threshold sent to the API as `'٥'`, `'1_0'` is refused instead of being read as 5 or 10 (the screen already sends numbers). A macro reminder rule can only apply to all companies; one saved on a single ticker never fired.
- Checked: pytest 635 passed, node 411 pass, tsc clean; a test for each. No screen change, so no UI audit.
- Looked at and left: a price crossing can raise both a live alert and an end-of-day alert, and a same-day up-down-up crossing makes one alert. Both are alert-design choices, not clear bugs.

# December 5, 2026 — Move-your-data errors, Unicode saved search, macro alerts, numeric private URLs

- **Move your data:** a refused import now lists the first few problems ("positions AAPL: …") instead of only "The import has problems". "That file was not found on this computer" no longer says the service is too old; only the router's own "Not found" does.
- **Saved web search:** names with non-ASCII letters (Ørsted, Éxample) now match; SQLite's `lower()` only folds ASCII, so both sides use the same Unicode case-fold (new SQL function `folio_casefold`, no schema change).
- **Alerts by company:** macro reminders (symbol `MACRO`) are counted as "no company" instead of a company row with a dead button.
- **Source URLs:** `https://127.1/`, `https://2130706433/`, `https://0x7f.0.0.1/` and trailing-dot hosts (`localhost.`) are now refused as private.
- Checked: pytest 633 passed, node 411 pass, tsc clean; new tests for each. Not checked: the import-problems text on screen with a real refused import; not yet published or built as an installer.

# December 4, 2026 — Financials chart says what the cash-flow trend plots

- For operating cash flow and capital expenditures the quarterly trend only has first-quarter points (later 10-Q figures are year-to-date). The chart caption now says that, instead of "Latest N reported quarters".
- Checked: tsc clean. Not checked: on screen (audit data has no SEC facts); not yet published to the desktop artifact or built as an installer.

# December 4, 2026 — Earnings reactions use New York market hours; insider counts say what they cover

- **Earnings reaction:** whether a report came before or after the 4:00 pm close, and which calendar day it belongs to, are now judged in New York time. They used your display timezone, so with Los Angeles or Tokyo selected a 4:30 pm ET report could be treated as pre-close and the reaction would leave out the after-hours move.
- **Insider activity:** a note under the cards says how many Form 4 filings have no structured rows saved and how many rows beyond a filing's first 8 are not counted, so "Code P / S rows" is no longer read as a full count.
- **Your positions in context** now reads the completed-daily-bar readings it is labelled with (it included the live quote's provisional bar).
- **Concentration warning** no longer says "30.0% … above your 30% limit": a weight that rounds to the limit is not reported.
- Checked: pytest 633 passed, node 409 pass, tsc clean, UI audit 120 screens with no problems.
- Not checked: the earnings and insider notes on screen (audit data has no earnings events or Form 4 rows); no test for the New York-time change because that code lives in a component file. Left alone: the Financials quarterly cash-flow chart spaces points evenly although only first quarters are kept; positions-panel price dates.

# December 4, 2026 — Holdings CSV download is dated

- The "Export holdings CSV" button saves `folio-holdings-YYYY-MM-DD.csv` (it always saved `folio-holdings.csv`, ignoring the service's dated name). The date is the browser's UTC date.
- Checked: tsc clean. Not checked: the download in a browser; not yet published to the desktop artifact or built as an installer.

# December 4, 2026 — Export every Technicals reading as CSV

- **Technicals:** "Export readings CSV" saves the companies currently shown (your search, group and sort applied) with every reading: RSI, MACD and signal, SMA 20/50, 52-week average and distance, range, 21/63-session returns, volatility, ATR, Bollinger %B and width, ADX with +DI/-DI, drawdown. A reading the service could not compute stays an empty cell; names that start with `=`, `+`, `-` or `@` are neutralised.
- Checked: pytest 633 passed, node 408 pass, tsc clean, UI audit 120 screens with no problems (it asserts the button is there).
- Not checked: opening the file in Excel or Sheets; the layout at 380px was looked at in the audit screenshot (the two buttons sit side by side under the heading without overflow).

# December 4, 2026 — Technicals table columns sort

- **Technicals:** click a column heading (Company, RSI, 52-week range, 21d return, volatility, ATR, Bollinger %B, ADX, drawdown) to sort. First click is largest first, then smallest first, then back to the default order. Companies with no reading for the column always stay at the bottom, never ranked as zero. The sort is per visit and is not saved.
- The UI audit now includes the Technicals screen (it was never audited before) and asserts the headings are sort buttons: 120 screens, no problems.
- Checked: pytest 633 passed, node 407 pass, tsc clean; I looked at the 1280px light heading row.
- Not checked: clicking the headings in a browser; the sorted order with real indicator values (the audit data has too little history to compute them, so every row shows "Building history").

# December 4, 2026 — Tickers in Week ahead, Groups today and Upcoming open the company

- **Week ahead** chips, **Groups today** best/worst tickers and **Upcoming for your holdings** now open the company window, like other ticker lists. Symbols you do not track (and events without a symbol) stay plain text, so nothing is a dead button.
- Checked: pytest 633 passed, tsc clean, UI audit 116 screens with no problems; the audit now asserts the Groups today tickers render as buttons (they do).
- Not checked: clicking each list in a real browser; Week ahead and Upcoming links on screen (audit data may have no saved events there).

# December 4, 2026 — Value-over-time names the holdings behind gaps and exports CSV; T / U / F go-to keys

- **Value over time:** under the chart, a line names which holdings have no saved close on the gap dates (top 3, most dates first), taken from what the service already reports. A new "Export this range as CSV" button writes date, value and the holdings without a close; gap dates keep an empty value, nothing is filled in.
- **Keyboard:** T opens Technicals, U Updates and F Financials (when no field is focused). The key list and the shortcut help now share one list (`src/shortcutKeys.ts`), so they cannot drift apart.
- Checked: pytest 633 passed, node 406 pass, tsc clean, UI audit 116 screens with no problems.
- Not checked: the gap line and CSV button on screen (the audit data has no gap dates, so the line does not render there); pressing the new keys in a real browser.

# December 4, 2026 — Heatmap CSV, access-key, quiet-hours and holdings-export hardening

- **Heatmap CSV export** now neutralises company names and groups that start with `=`, `+`, `-` or `@` (it was the one export without the guard); it shares `cell()` with the market-screen export.
- **Access key:** a key with a non-ASCII character (a smart quote or non-breaking space from pasting) now gets "The access key is incorrect." and counts toward the lockout, instead of a Python error text.
- **Quiet hours** sent through the API must be `HH:MM` with two digits; `8:0` used to be saved and inverted the window for push.
- **Holdings CSV** no longer shows float noise in cost basis (`0.30000000000000004`).
- **Startup:** `FOLIO_AUTO_BACKUP_KEEP` or `FOLIO_SLOW_REQUEST_MS` set to a Unicode digit such as `²` no longer stops the service from starting.
- Checked: pytest 633 passed, node 404 pass, tsc clean, UI audit 116 screens with no problems; the new tests fail without the fixes.
- Not checked: opening the exported CSVs in Excel or Sheets; a real pasted key. Left alone: desktop-notification cursor uses the browser clock (lower confidence, not proven); the holdings button still saves as `folio-holdings.csv`, not the dated name.

# December 4, 2026 — Web Push no longer stalls behind old alerts; notes and Technicals say what they show

- **Web Push:** delivery took the 100 oldest unread alerts and only then skipped ones already sent. A new device marks every existing alert as sent but leaves them unread, so with 100+ unread alerts new ones were never pushed. The "already sent" filter is now in the query.
- **Folio note badge** says "Saved" only for what the service holds, not for text you have typed.
- **Technicals table headers** now say "20d volatility (annualized)", "ATR (14) / price" and "20-session drawdown", matching the company window.
- **Dates on notes and search rows** use your timezone instead of the UTC date (a note saved at 8:30 PM showed tomorrow's date).
- **Notes export** quotes each note, so note text cannot create fake `## Dec 31 - Company page; installers carry their own Python

- New Company page: one ticker's chart, returns, position, dividends, note, SEC filings, news, dates, alerts and annual figures.
- Mac and Windows installers include Python and Folio's packages, so nothing else needs installing. Portable zips and the Claude app still need Python.
- New Stats page: tracked counts, alerts per day, by type and by company (last 30 days), return against SPY, monthly and up/down figures.
- Not checked: installing on a real Mac or Windows PC.

## Dec 23 - phone screen fixes (second-round review)

At 380px the price strip now has its own row and the Company column is narrower; an empty sector breakdown no longer lists 11 blank funds; the market screen badge reads "No saved quotes"; news hour labels no longer wrap.

## TICKER` sections, and shows a readable UTC time.
- Checked: pytest 632 passed, node 403 pass, tsc clean, UI audit 116 screens with no problems; the new push test fails without the fix.
- **Also:** the private-notes export from this browser quotes note text like the service export, and Options Lab says when an over-budget position makes the "pulls ahead" counts compare different dollar amounts.
- Not checked: real Web Push to a real device; the new badge, date and over-budget states on screen (audit data does not trigger them).

# December 4, 2026 — Countdown chips for FOMC/BLS dates, "5% or more" and movers say what they cut

- Event countdown chips for date-only events (FOMC, BLS, featured dates) now count to the event's own calendar date. For a Los Angeles time zone the chip said "Today" the day before the event.
- Technicals "Moves of 5% or more": the three names shown are now the biggest moves (they were the first three alphabetically), with "+N more".
- Market Screen movers: the 5 gainers / 5 losers are labelled "showing the biggest 5 of 8 gainers" when more exist. The service returns `gainers_total` and `losers_total` (additive).
- Checked: tsc, build, 630 Python and 402 node tests, 116-screen UI audit with no problems. Not seen on screen: the countdown fix and the new notes (test data has fewer than 6 movers and no LA-zone date-only events).

# December 4, 2026 — Portfolio and market pulse: mixed-session prices flagged, date and sign fixes

- Portfolio coverage line: when the oldest holding price is two or more days older than the newest, it now adds "oldest price is from YYYY-MM-DD, so totals mix sessions". Before, "Today's change" could net a week-old move against yesterday's and show "2 of 2 priced" with no warning. The service also returns `newest_price_at` (additive).
- Market pulse "Latest close" no longer shows the next day when the browser and the Settings time zone differ (a calendar date is now formatted as a date, not as a moment).
- A change under half a cent of a percent no longer prints "+0.00%" or "-0.00%"; it prints "0.00%", matching the dollar cell beside it.
- Not changed: a holding priced from an old daily bar is still not counted in "N priced from a quote that is no longer current" (that count is for live quotes only).
- Checked: tsc, build, 630 Python and 401 node tests, 116-screen UI audit with no problems. Not seen on screen: the mixed-session note (test data prices are all recent).

# December 4, 2026 — Company readings: stray "?" fixed, ADX wording, chart readout, honest technicals copy

- The MACD readings showed "$0.40 ? above signal" (company detail) and "Above signal ? hist $0.25" (Technicals table): the lost "·" separator is back.
- "ADX needs 27+ sessions" is now 28+ (the indicator returns nothing below 28).
- Chart screen-reader readout in daily ranges now compares each bar with the previous bar, like the visible header, instead of the newest bar's previous close.
- The Technicals page said readings use "completed daily bars"; it now says a newer saved snapshot counts as today's bar, so readings can move during the session (that is what the service does).
- Not changed: "52-week range" panel (365 calendar days, 20+ bars) vs the readings row (252 sessions); possible extended-hours bars in the 1D chart limit were not proven.
- Checked: tsc, build, 630 Python and 401 node tests, 116-screen UI audit with no problems. Not seen on screen: the chart readout (needs keyboard focus on a bar).

# December 4, 2026 — Watchlist: archived names leave the counts and groups, tidier group names

- Archived tickers no longer count in "Your watchlist N" / "Your companies N", no longer appear in the company lists, and a group whose only members are archived no longer shows in the sidebar or group dropdowns (they still appear under Settings → Archived tickers, and come back when restored).
- Group names are trimmed and "AI" / "ai" are one group (first spelling kept) when a company is saved; older saved groups are not rewritten.
- Saving a company now says what is wrong ("Use at most 25 groups", "Each group name needs 1 to 90 characters", company name) instead of one vague message.
- If the group you were filtering by disappears (you removed it from its last company), the filter resets to All groups instead of showing an empty table.
- Not changed: clearing a CIK still can't be done from the form (the background sync passes a blank CIK and would erase real ones); a stale "unverified" status can still come back on Restore in a rare archive → edit → archive sequence.
- Checked: tsc, build, 630 Python and 401 node tests, 116-screen UI audit with no problems. Not seen on screen: the group-reset and the archived-count change (test data archives nothing).

# December 4, 2026 — Reports: honest counts, a document edit that stuck, a warning for thin reports

- Saved reports, the investment diary and Saved documents are capped (80/100/100). They now show the true total ("80 of 96", "Showing the newest 100 of 105 entries") instead of looking complete.
- Saving the same document text again with a different ticker used to keep the old ticker and still say "Document saved"; the new ticker now wins (a blank ticker never erases one).
- Run now: when the report that was just saved is marked blocked or partial (no evidence), the card says so instead of only "Report saved".
- The schedule API refuses a day of the month for reports that don't use one, and refuses removing it from reports that do.
- Not changed: there is still no way to page back to reports older than the newest 80; old ones are kept in the database.
- Checked: tsc, build, 627 Python and 401 node tests, 116-screen UI audit with no problems. Not seen on screen: the new totals and the thin-report warning (test data has few runs).

# December 4, 2026 — Alert inbox: unread alerts hidden by the default filter are now pointed out

- The inbox opens on "Key developments", which hides price, RSI and volume alerts, so the header could say "1 unread" while the list showed "No alerts match this view". The heading now adds "N unread outside Key developments — show all alerts" (one click switches to All alerts).
- Checked: tsc, build, 624 Python and 401 node tests, 116-screen UI audit with no problems; the audit now asserts the hint renders (test data has unread price alerts).
- Not changed: which alert kinds count as "key" (a design choice).

# December 4, 2026 — Alert rules: no zero thresholds, no duplicates, no silent no-op alert actions

- New alert rules for price above/below, volume and daily move must have a threshold above zero. A daily-move rule at 0 alerted on every ticker every day.
- The service now refuses a rule that duplicates an existing one (same signal, target and threshold), including from the company-page alert form that skipped the check. A caller-supplied id can no longer turn an existing rule (e.g. the built-in macro rule) into another alert type.
- Older rules already saved are never re-judged: switching one off, or deleting it, still works even if it has a zero threshold or a twin.
- Mark read / snooze on an alert that no longer exists now says "Alert not found" instead of reporting success.
- Not changed (design calls): rules on unconfirmed/sold/archived tickers are still allowed (they can never fire until confirmed); the header unread badge still counts alerts that the default "key" inbox filter hides.
- Checked: tsc, build, 624 Python and 401 node tests, 116-screen UI audit with no problems (its test-data seeding hit the new duplicate refusal and now skips duplicates of built-in rules). Not seen on screen: the new rule error messages.

# December 4, 2026 — Watchlist CSV import: more file shapes, honest counts

- Semicolon- and tab-separated files (common spreadsheet exports) now import; before, every row was "Invalid ticker".
- More ticker header names are recognised ("Tickers", "Symbols", "Ticker Symbol", "Stock Symbol", "Code"); a "Tickers" header was previously imported as a company called TICKERS.
- The problem count shows the real total with "first 50 shown" instead of stopping at 50.
- A ticker that is archived or sold is skipped with that reason (and a pointer to Archived tickers), not "already on this monitor".
- Removing a holding (quantity 0) now says "Holding removed" instead of "Holding saved".
- Not changed: an average cost of 0 is still accepted (could be gifted shares); say if it should be refused.
- Checked: tsc, build, 619 Python and 401 node tests, 116-screen UI audit with no problems (see commit). Not seen on screen: the new toast and the "first 50 shown" text.

# December 4, 2026 — Calendar filter: saved categories that no longer exist no longer blank the calendar

- If this browser's saved calendar category filter held only ids Folio no longer has, every event was hidden. It now falls back to all categories. A deliberately empty filter (everything unchecked) is still respected.
- Checked: tsc, build, 617 Python and 401 node tests, 116-screen UI audit with no problems. Not seen on screen: the stale-id case (no audit data stores one).

# December 4, 2026 — Saved views, reading list and sidebar pins: no more silent limits

- Sidebar "Pinned companies" no longer counts or blocks on pins for companies that were removed or renamed (a "12/12" badge with no rows).
- News search is limited to 240 characters; longer text could be saved in a view and then dropped when Folio reloaded.
- Reading list: when it holds 100 stories, saving another now says it is full instead of quietly dropping the oldest.
- Saved searches: need 2+ characters and an exact duplicate (name, text, scope) is refused with a message.
- Source health and Alert cooldowns now take part in Settings search like the other sections.
- Checked: tsc, build, 617 Python and 401 node tests, 116-screen UI audit at 1280/380 dark and light with no problems. Not seen on screen: the full-list message and the duplicate-search message (no audit data fills them).

# December 4, 2026 — UI review follow-ups: links, phone header, visible breadth date

- "Open original source" in Saved documents is now underlined and green like other links, with a larger tap area on phones.
- Market Screen Winners/Losers header: on phones the longer "older price, not ranked" sentence gets its own line instead of a 60px column.
- The Up/Down/Flat chip now shows its "as of" date as text (not only a hover tooltip).
- Empty-state wording no longer says "form on the left" (on a phone it is above).
- Checked: tsc, build, suites and the 116-screen UI audit pass. The UI audit now also asserts that the "Open original source" link and the "older price … not ranked" note actually render (test data has both); their look at 380px was not inspected by eye.

# December 4, 2026 — Review follow-ups: Treasury keeps good rows, FOMC rollover is stricter, a date-proof test

- Treasury yield poll: if this year's CSV has data but last year's fetch fails (early January), the good rows are kept instead of falling back to the page that shows no rows.
- FOMC: only a two-month cell ("Jan/Feb", "Dec/Jan") can end in the next month; a malformed single-month cell like "Jan 31-1" is skipped. New tests for the December→January rollover.
- The bad-minute test no longer depends on a fixed 2027 date (it would have passed without checking anything after January 2027).
- Checked: data-integrity review of the last 16 commits found no invented data, schema change, user-data write or buy/sell wording; full suites and the UI audit pass.

# December 4, 2026 — Financials explains blank quarterly cash-flow cells

- Quarterly view now says why later quarters of cash-flow rows can be blank: 10-Q cash-flow facts are year-to-date, only three-month periods are shown, and Folio does not work out missing quarters.
- Checked: tsc, build, suites and UI audit pass. Wording only; no numbers changed.

# December 4, 2026 — Honest labels on Market Screen, Options Lab, Financials and Geopolitics

- **Market Screen**: a move that rounds to zero shows as "0.00%" instead of "+0.00%" / "-0.00%" (same as the sector breakdown). Winners/Losers now say how many tracked names have an older price and are not ranked.
- **Options Lab**: when the reference price comes from a live snapshot it reads "Latest saved price · Dec 4, 10:59 AM" instead of "Daily close · 2026-12-04T15:59:48…".
- **Financials**: if the last SEC refresh failed the pill says so, instead of "Awaiting first SEC refresh" (which suggested nothing had ever loaded).
- **Geopolitics & policy**: when more than 40 stories match, it says "Showing the newest 40 of N"; the empty message differs between "nothing saved yet" and "nothing matches the filters".
- Checked: tsc, build, full suites and the UI audit pass. Not checked on screen: the new notes themselves (the audit data has no older-priced names, failed SEC refresh, or more than 40 stories).
- Reported but not changed: quarterly cash-flow rows are blank after Q1 because SEC 10-Q cash-flow facts are year-to-date and Folio will not invent quarters; a one-line explanation there would help.

# December 4, 2026 — Timezone box suggests real zone names

- Settings › Timezone is still a free-text box, but now offers the browser's list of real zone names (for example America/New_York) as you type, so a typo is less likely. The box still accepts anything the service accepts.
- Checked: new node test (never throws, empty when the browser has no list); tsc, build, suites and the UI audit pass. Not checked: how the suggestion dropdown looks in each browser (it is the browser's own control).

# December 4, 2026 — Reminder setting keeps a custom value; breadth chip shows its date

- Settings › "Remind me before confirmed events": a value set outside the four presets (for example through the API) showed a blank box. It now shows "Custom: 48 hours before" and keeps the value.
- The Up/Down/Flat chip's tooltip now includes the date of the prices it is based on.
- Checked: new node test for the chip date; tsc, build, suites and the UI audit pass (the audit data uses a preset reminder, so the Custom option itself was not seen on screen).

# December 4, 2026 — Removed feeds can be undone; each feed shows when it was last checked

- Settings › News & sources: removing a feed now shows "Feed removed. Undo" (same toast as rules and events). Undo re-adds the feed with its saved label; a feed that was paused comes back enabled. The old stories already saved from the feed were never deleted.
- Every working feed shows "Last checked …" (or "Not checked yet"), not only paused ones.
- Checked: tsc, build, full suites and the 116-screen UI audit pass. Remove → Undo → feed back is now part of the UI audit (a labelled test feed in the throwaway data dir) and passes in dark/light at 1280 and 380.

# December 4, 2026 — Small clarity fixes: holdings without a price, 52-week basis, backup times, document list

- **Allocation** now names the holdings that have no price ("2 holdings have no price and are not counted (ABC, XYZ)") and shows the oldest price date.
- **52-week range** says what it is based on ("Based on 25 saved daily bars · as of Dec 3, 2026"), so a short history is not mistaken for a full year.
- **Local backups** list times in the Settings timezone like the rest of the app.
- **Saved documents** (Research › Documents & diary) show an empty message, "General" when no ticker was given, and an "Open original source" link when a secure link was saved.
- **Events › Calendar coverage** uses plain words ("Connected", "Partly available") instead of raw status codes.
- Checked: new node tests; full suites (615 pytest, 399 node, tsc, build) and the 116-screen UI audit pass. Not checked: appearance with a real long history of backups or documents.

# December 4, 2026 — Feed items dated only with dc:date are kept

- RSS items that carry their date only as `<dc:date>` (common on older publishers) were skipped without any message. They are now read. Items with no readable date at all are still skipped, never given a made-up date.
- Checked: new test in `tests/test_ical_zone_and_times.py`; full suites and UI audit pass. Not checked: whether any of your configured feeds actually use `dc:date`.

# December 4, 2026 — Amazon and Reddit event pages say when they can't be read

- Both investor pages now fill their event list with JavaScript, so the page Folio downloads never contains events. Amazon quietly showed a healthy "no events" source; Reddit showed a vague parse error. Both now say "loaded by JavaScript, so Folio cannot read them from the page". No events are invented. Checked on copies of today's live pages (both give the new message) and with a test; pages that do list events still parse.
- Found, left as is: companies that file in other currencies (Cameco in CAD, ASML in EUR) show no financial facts, because Folio only reads USD figures and will not relabel other currencies as dollars. Broadcom's and GDELT's pages could not be fetched here, so were not checked. SEC filings, Form 4s, 45 issuers' filing lists and ~20 RSS feeds parsed correctly on live data.

# December 4, 2026 — Notes search finds accented tags and ignores punctuation noise

- Searching notes for a tag like "café" found nothing (tags were matched as stored JSON text), while searching `[` or `"` matched every note. Notes and tags are now compared as real text, case-insensitively. Nothing stored was changed.
- Checked: new `tests/test_notes_search.py` fails on the old code, passes now; full suites and the UI audit pass.

# December 4, 2026 — FOMC meetings that cross two months are no longer skipped

- The Fed page labels a meeting like January 31–February 1 as "Jan/Feb" with dates "31-1"; those were silently dropped. They now show as "January 31–February 1, 2027". Same-month meetings and their ids are unchanged.
- Checked: new test in `tests/test_ical_zone_and_times.py`; a copy of today's live Fed page still gives the same titles. Not checked: a real cross-month meeting on the live page (none is published yet).

# December 4, 2026 — Treasury yield curve reads Treasury's official CSV again

- Treasury's TextView page now builds its table with JavaScript, so the parser saw no rows and the Treasury source could never save evidence. The poll now reads Treasury's own CSV export (same par-yield columns) first, with the old page as fallback. Rows without a value are still skipped, never filled.
- Checked: ran the poll against the live Treasury CSV into a throwaway database — saved `treasury:yield-curve:2026-12-03` (10-year 5.08%). New tests in `tests/test_ical_zone_and_times.py`. Not checked: behaviour on the first trading days of January (falls back to last year's file); never tried against your real service.

# December 4, 2026 — BLS calendar was empty; bad times and null news fields no longer abort a poll

- **BLS release calendar**: the live feed labels its times `TZID=US-Eastern`, which is not a standard zone name, so every release (CPI, jobs, …) was silently dropped and the source showed "unavailable". `US-Eastern/Central/Mountain/Pacific` now map to the real zones (issuer iCal feeds too); other unknown zones are still refused. Checked on a copy of the live BLS file: 0 → 135 upcoming events.
- **Announced times** like "8:75 a.m." no longer crash the feed poll (and block every item after it); the event is kept date-only.
- **Massive news** with null `results`, `tickers` or a text `publisher` no longer loses the whole hourly batch.
- Checked: new `tests/test_ical_zone_and_times.py` fails on the old code and passes now. Full suites: 609 pytest, 396 node, tsc, build and the 116-screen UI audit all pass.
- Found but NOT changed: Treasury yield-curve page now renders its table with JavaScript (parser sees no rows; needs the site's `/api/rates` feed, unverified); "EST/PST" text in summer is read as local Eastern/Pacific time (issuers often mean that, so left); calendar poll rewrites `published_at` each cycle; notes search on non-ASCII tags; FOMC "Jan/Feb"-style month cells skipped.

# December 4, 2026 — Updates "Up next" dates, shared feed addresses, unread count beyond 500, CSV row numbers

- **Updates → Up next / Confirmed dates** formatted every event as a clock time in the device's zone and dropped a date-only event once midnight New York passed. A date-only event (FOMC, "(date only)" issuer dates) could show the previous day with an invented time. It now uses the same date logic as the Calendar: date-only events show "· date only" on the right day, and stay listed all day. Timed events use your Settings time zone.
- **Connect a feed** with an address already saved for another company used to change that feed's label and report success. It now says "This address is already saved for <ticker>" and changes nothing.
- **Unread alerts** badge, page title and the Updates tile counted only the newest 500 alerts, so older unread ones were missed. The service now sends an `unread_alerts` total (additive field) and the UI uses it. The alert list itself still shows the newest 500, as it says.
- **Watchlist CSV import** error rows now carry the file's real line number even when the file has blank lines.
- Files: `src/UpdatesDesk.tsx`, `src/App.tsx`, `src/types.ts`, `backend/server.py`, `backend/store.py`, `backend/insights.py`; tests `tests/test_round_shared_urls_unread.py`. No schema change.
- Checked: 605 Python and 396 JS tests, tsc, UI audit 116 screens no problems; viewed the 1280px Updates "Up next". Not checked: a date-only event in a far-west device zone by eye (the shared calendar helper is already tested for it).

# December 4, 2026 — deleted defaults stay deleted; stricter inputs; Bollinger in the technical filter

- **Deleted defaults came back at every restart.** The two default Bollinger alert rules, the Macro and Nuclear-sector rules, and an official company feed you removed were all re-created at the next start. A default rule is now added only the first time (a `schema_migrations` marker); a removed feed's id and URL are remembered in a new small table `official_feed_suppressions` (additive) and not re-seeded. One-time effect on an existing install: a default rule you had already deleted before this update is added back once, then your next deletion sticks. Disabling a rule always persisted.
- **Import** did not check that a name was text: `name: null` was saved as a company called "None". The validator now rejects it, like saving does.
- **Alerts filter** "Price and technical alerts" now includes Bollinger-band alerts.
- **Alert actions** (`/api/alerts/action`) now return an error for an unknown action or a missing/non-text id instead of "success"; `/api/alerts/stats?days=abc` gives a plain message.
- **Export records** note now says it holds only the newest 500 alerts and no settings (holdings are in the instruments list).
- Files: `backend/store.py`, `backend/server.py`, `backend/tracking.py`, `backend/extras.py`, `src/alertFilters.ts`, `src/App.tsx`; tests `tests/test_deleted_defaults_and_inputs.py` and one case in `tests/alert_filters.test.mjs`.
- Checked: 602 Python and 396 JS tests, tsc, UI audit 116 screens no problems. Not changed: an unknown alert id still reports success (so bulk actions on alerts removed in the meantime keep working).

# December 4, 2026 — four correctness fixes (stale 5D/1M movers, imported Bollinger choices, "-0.00", held-but-unverified)

- **Movers 5D / 1M:** a company whose saved daily history stopped before the newest session (failed refresh, delisted) was listed as a current mover with its old change. It is now counted as "unpriced", like the 1D view already did.
- **Import:** a saved export could not switch off the two default Bollinger alerts on a fresh install (they use a different rule id), so your choice was skipped. They now take your saved choice.
- **"-0.00" / "-0.0%":** the Movers percent, the 52-week range ("-0.0% from high"), the holding Markdown copy and the value-history summary showed a minus sign on amounts that round to zero. They now use one shared rounding helper (`signedFixed`).
- **Held company left unverified:** Edit company let you un-verify a company you hold shares in. That quietly stopped its price refresh and alerts while the portfolio kept counting the old price. The service now refuses and says to confirm the identity.
- Files: `backend/rounds2.py`, `backend/migrate.py`, `backend/store.py`, `src/panelFormat.ts` and four `src/*Logic.ts` files; tests `tests/test_movers_stale.py`, `tests/signed_zero.test.mjs`, one case in `tests/test_migrate.py`. No schema change, no data touched.
- Checked: 598 Python and 395 JS tests, tsc, UI audit 116 screens no problems. Not checked: the un-verify refusal message in the Edit company window by eye; real data.

# December 4, 2026 — save and restore the things only this browser holds

- Settings → Data & privacy → **This browser's saved items**: **Save to file** writes your private company notes, the saved-stories reading list, saved news views and pinned companies to one JSON file. **Restore from file** puts them back after a confirmation (it replaces what is in this browser) and reloads. Only those four known items are ever read or written; theme, sign-in and everything else are left alone, and unknown entries in a file are ignored.
- Files: `src/browserDataLogic.ts`, `src/BrowserDataBackup.tsx`, `tests/browser_data.test.mjs`; one mount line in `src/App.tsx`; the privacy text now points to it. No service, schema or data-folder change.
- Checked: 595 Python and 393 JS tests, UI audit 112 screens no problems (the audit confirms the button is present). Later the same day the audit gained a real round trip in headless Chromium (save a throwaway pin to a file, wipe it, restore from the downloaded file, reload, pin is back); it passes at 1280/380, dark and light.

# December 4, 2026 — Data & privacy page now says what clearing browser data deletes

- The "Where your data lives" panel said that clearing site data only resets view choices. Your private company notes, the News saved-stories reading list and saved news views are also stored only in the browser, so clearing site data deletes them. The text now says so and points to **Export notes** on the same page.
- Not changed: the reading list and saved views still have no export of their own (only notes do). Say if you want one.
- Checked: full audit (595 + 390 tests, 112 screens, no problems). Copy-only change in `src/DataPrivacySummary.tsx`.

# December 4, 2026 — Overview watchlist follows your groups; pinned in search; News keys in the help

- **Overview "Your watchlist":** the tabs were fixed seed names (Compute / Power / Nuclear) and the order favoured fixed seed tickers, so anyone whose groups differ saw dead tabs. The tabs now come from your own groups (first four, plus the active one) and the six rows are held positions first, then pinned companies, then your list order. The Watchlists page already used your groups.
- **Ctrl-K search:** with nothing typed, your pinned companies are now offered first (marked "Pinned").
- **Keyboard help (`?`):** lists the News list keys (J/K, O, S, M) that already worked.
- Files: `src/overviewWatchlist.ts` (+ `tests/overview_watchlist.test.mjs`), `src/QuickSearch.tsx`, `src/ShortcutHelp.tsx`, mounts in `src/App.tsx`. No backend or schema change.
- Checked: 595 Python and 390 JS tests, tsc, UI audit 112 screens no problems; the Overview screenshot shows the test data's own group tabs. Later the audit also pins a test company, opens Ctrl-K (the pinned company leads, marked "Pinned") and opens the `?` help (News keys listed), at 1280/380 dark and light; both pass and I viewed the 380px dark screens. Not checked: a real device.

# December 4, 2026 — "Back up now" in Settings

- Settings → Data & privacy → Local backups has a **Back up now** button. It saves one more snapshot beside the daily ones, named `folio-YYYYMMDD-HHMMSS-manual.sqlite3`, so you can take one before a bulk action or import. The newest 5 manual snapshots are kept; the daily ones (newest 7) are never touched by it.
- It refuses, with a message, if the copy would leave under 1 GiB free, and if a backup was already made in the same second. It writes a temporary file first and only renames it into place when complete.
- New route `POST /api/backups/now`; the listing and integrity check accept the manual names. No schema change, no change to your data.
- Checked: new tests (`tests/test_manual_backup.py`) for naming, listing, integrity check, rotation, the free-space refusal and double-click; full audit clicks the button on a throwaway data folder.

# December 4, 2026 — Watchlists and Portfolio remember your sort and filter

- The Portfolio sort and filter and the Watchlists sort and filter now survive a reload (saved in this browser/app only, like the alert inbox filter). A saved value that is no longer valid falls back to the default.
- Files: `src/persistedChoice.ts`, small constants in `src/portfolioTable.ts` and `src/watchlistUtils.ts`, four lines in `src/App.tsx`; `tests/persisted_choice.test.mjs`. No backend or schema change.
- Checked: 591 Python and 388 JS tests, tsc, UI audit 112 screens no problems. Not checked: reloading in a real browser with a saved choice (the read/validate logic is unit-tested; the hook itself is not).

# December 4, 2026 — edit an alert rule's threshold, block exact duplicate rules

- Alert rules with a number (price, RSI, daily move, volume, drawdown) now have an **Edit** button: change the threshold in place instead of deleting and re-creating the rule. The number is checked against the same ranges the service enforces; the service still validates it.
- Creating a rule that exactly matches an existing one (same signal, target and number) now shows "You already have this alert rule." and saves nothing.
- Files: `src/RuleThresholdEdit.tsx`, `src/ruleEditLogic.ts`, `src/rule-edit.css`, mount lines in `src/App.tsx`; `tests/rule_edit.test.mjs`. No backend or schema change (`/api/rules` already upserts by id).
- Checked: 591 Python and 386 JS tests, tsc, build, UI audit 112 screens at 1280/380 dark and light with no problems (the audit now opens the editor). Not checked: with real rules on a real device. Not yet in the published bundle or installers.

# December 4, 2026 — populated-screen layout fixes (long titles, filters, contrast)

The UI audit now seeds more labelled test data in its throwaway folder only (saved alerts, headlines with very long and unbroken titles, a sold sample company, extra alert rules, notes and documents), so populated screens are audited too (108 screens). It found real phone-width problems, now fixed:
- **Company window:** a source link in "Saved source context" stuck out 6px past the dialog.
- **Alerts and Updates:** very long or unbroken titles ran past the card edge; they now wrap. The Updates "Source type" select and "Full News archive" button no longer squash, News filters stack full width, and "Mark shown read" no longer breaks into three lines.
- **Headings:** "Alerts by company" and Events "Company event inbox" match the other panel headings.
- **Contrast:** the Reports "Offline" badge text is darker (about 6.6:1).

Checked: 591 pytest, 384 node tests, tsc, build, 108-screen UI audit with no problems; Alerts (all) seen at 380px. Not checked: report runs (not seeded), the 1280px populated screens by eye, a real phone, real data.

# December 4, 2026 — more phone-width fixes (Market Screen, Updates, text sizes)

- **Market Screen:** opening Pinned tickers no longer makes the page scroll sideways; the More menu now stays inside the screen and closes with Escape or a tap outside (focus returns to the button).
- **Updates:** the Source type select fits its panel with its arrow visible.
- **Tap targets and text:** footer and "Source" links are at least 32px tall on a phone; about 60 more labels that were 7-10px are now 11px.
- **Audit:** the UI audit now includes the Updates screen and Market Screen's Pinned and More states (92 screens) and fails if the More menu does not close on Escape.

Checked: 591 pytest, 384 node tests, tsc, build, 92-screen UI audit with no problems; Pinned/More/Updates measured at 380px in a real browser. Not checked: screens that need data the sample set lacks (Reports sources, Earnings, web discovery, options table with real data), a real phone. Known cosmetic: the Updates "Full News archive" link wraps to three lines at 380px.

# December 4, 2026 — phone-width (380px) fixes

A phone-width audit found eight real problems; the fixes:
- **Company window and Add company:** the title bar and Close button now stay at the top while you scroll, and the page behind no longer scrolls with the dialog.
- **Mobile menu drawer:** closed, its links are no longer reachable by Tab; open, focus moves into it, Tab stays inside, and Escape closes it and returns focus to the menu button.
- **Tables:** the sticky Company column is capped at 45% of the width and focused cells scroll clear of it.
- **Events calendar:** tap anywhere in a day to select it (not only the small number); event chips become colour bars on a phone (the 8px text did not fit); weekday labels are 11px.
- **Touch targets:** the alert on/off switch, section headers (summary rows), sort headers, chart range buttons and checkbox rows have at least a 32px tap area.
- **Text:** about 150 labels that were 7-10px are now 11px on a phone. Inputs are 16px so iOS Safari does not zoom in on focus.

Checked: 591 pytest, 384 node tests, tsc, build, 80-screen UI audit with no problems; drawer and dialog behaviour confirmed with Playwright at 380px in light and dark; Events seen at 380px. Not checked: a real iPhone or Android device, resizing across 760px with the drawer open, Market Screen, Reports, Updates, Technicals, Financials. Still small by design: inline text links, chart axis text, ticker-logo initials.

# December 4, 2026 — Settings errors now show the warning icon too

Errors raised on the Settings screens (push, background checks, feeds) went through the plain toast and showed the green check. They now use the same alert path as other errors: warning icon, alert role. Checked: tsc, 591 pytest, 381 node tests, 80-screen audit (no problems). Not checked: triggering a real Settings error on screen.

# December 4, 2026 — keyboard and screen-reader fixes

A keyboard-only audit in a real browser found five problems; all are fixed:
- **Quick search** no longer lets Tab leave the dialog (hidden tabs were counted as focusable).
- **News search box** and the **"no saved date" chips** on Events now show a focus ring (one used an undefined colour that cancelled the ring).
- **Messages** ("Holding saved", errors) now sit in a permanent live region so screen readers announce them; failures use a warning icon and an alert role instead of the green check.
- A **"Skip to main content"** link is the first stop when you press Tab.

Checked: 591 pytest, 381 node tests, tsc, build, 80-screen UI audit with no problems; keyboard behaviour confirmed with Playwright in light and dark at 1280px (60 Tabs stay inside quick search; skip link moves focus to the main area). Not checked: a real screen reader, the new focus rings on real news/event data (tested on injected elements), 380px keyboard use. Not fixed: errors raised inside Settings still show the check icon.

# December 4, 2026 — company window audited; footer buttons no longer run off the screen

- The UI audit now opens a company window (at 1280px and 380px, light and dark), checks it for overflow, bright dark-theme surfaces, low contrast and clipped controls, and seeds one clearly labelled sample event ("Sample event (test data)") so the saved-dates panel shows content. The audit is now 80 screens.
- That check found a real bug: at 380px the "Pin company" and "Copy summary" buttons in the company window's footer sat off the left edge. The footer buttons now wrap onto two rows.

Checked: 591 pytest, 379 node tests, tsc, build, 80-screen UI audit with no problems; the footer seen at 380px in light mode. Not checked: the window with real news, notes or alerts; dark-mode footer by eye (the audit passes it).

# December 4, 2026 — company at a glance, date gaps, alerts by company

- **Company window > At a glance:** that company's upcoming saved dates (with countdown), its latest 5 alerts and unread count, and how many alert rules apply (symbol, group and all-company rules). Alert counts say they come from the latest 500 saved alerts.
- **Events > "Companies with no saved upcoming date":** which watched companies have no future date saved, as chips that open the company. It says a missing date only means no connected source has confirmed one.
- **Alerts > Alerts by company:** which companies your saved alerts cluster on (top 8: total, unread, latest), with the same 500-alert note. Companies open from the table.
- A move that rounds to 0.00% now shows no sign.

Checked: 591 pytest, 379 node tests, tsc, build, 76-screen UI audit with no problems; Events and Alerts seen at 380px in light and dark (Alerts by company shows its empty state because the audit's test data has no alerts). Not checked: the company window's new panel on screen, clicking the chips and buttons, real data.

# December 4, 2026 — late-evening quotes counted in movers; bad input returns 400

- **Movers, breadth and group performance** compared a live quote's UTC date with daily bars' New York dates, so a ticker whose last price printed after 7pm ET (winter) was counted as "unpriced" and dropped from averages. They now use the New York session day, as the screens already did.
- **Bad input:** an event with a missing or non-text date, or an instrument with a non-text symbol or name, now gets a clear 400 instead of a 500 or a junk "NONE" ticker.

Checked: full pytest (new tests cover both). Not checked: the UI (no frontend change), real data. Not fixed: other optional text fields (feed labels, rule ids) still accept non-text values; low impact since the app never sends them.

# December 4, 2026 — alert rules show their last alert, and why a rule can't fire

Each alert rule now has a line under it: "Last <type> alert for <target>: <date>", or "No alert of this type in your latest 500 saved alerts". If the rule's company is sold, archived or unverified (the service skips those), an amber "Skipped: ..." line says so. It says "last alert of this type", not "last time this rule fired", because alerts don't record the rule's threshold. The "price from <date>" label adds the year when the price is over 300 days older than the newest session.

Checked: 583 pytest, 366 node tests, tsc, build, 76-screen UI audit with no problems; the row layout is intact at 380px in light and dark. Not checked: the "Last ... alert" and "Skipped" lines on screen (the audit's test data has no alerts or inactive companies; unit tests only), real data.

# December 4, 2026 — cost basis, saved-notes browser, accessibility and honesty fixes

- **Portfolio > Cost basis:** what you paid (shares × average cost) next to value and profit/loss %, sortable. Unpriced holdings show "— no price" and are left out of the totals.
- **Settings > Data & privacy > Saved notes:** lists every note saved in Folio, with tag filters and a button to open the company. Notes kept only on this device are not listed (the panel says so).
- **Fixes:** a source marked "ok" with no recorded success is now "unknown" (was "healthy, last success never"); the 52-week range uses the New York date; a tiny negative amount shows "$0.00", not "−$0.00"; the holdings and group-trend tables can be reached by keyboard; alert-rule buttons now name the company and threshold for screen readers; the holdings note stays visible while the table scrolls.

Checked: 583 pytest, 362 node tests, tsc, build, 76-screen UI audit with no problems (new panels seen at 380px). Not checked: real data, keyboard/screen-reader use, a holding with no price on screen (unit test only).

# December 4, 2026 — holdings: prices from earlier sessions are labelled

A holding whose saved price is from an earlier session than the newest one now shows "price from <date>", with a note under the table. Totals are unchanged (they still use the saved price). The UI audit's sample data ends one test ticker 4 sessions early so the label is exercised (test data only).

Checked: 581 pytest, node tests, tsc, build, 76-screen UI audit with no problems. Not checked: real data, a real PC.

# December 4, 2026 — wide tables fade out while more columns are hidden

Holdings, watchlist and other scrolling tables now fade on the right edge while columns are still off-screen, so it is clear they scroll sideways (pure CSS, no colours, so dark mode is unaffected; browsers without scroll-driven animations scroll as before).

Checked: 581 Python tests, node tests, tsc, build, UI audit of 76 screens with test holdings, 380 px screenshot. Not checked: macOS desktop webview (older WebKit scrolls as before without the fade).

# December 4, 2026 — sign-in lockout can't block this computer; UI check with test holdings

Ten wrong access keys from a phone on the tailnet (which reaches the service through 127.0.0.1) or from a DNS-rebinding web page used to lock this computer's own desktop app and browser out of signing in for five minutes; the local sign-in is now exempt from that lockout (other devices still are locked out after ten wrong keys). The /verify-folio screen check now seeds three clearly labelled test companies (ZZTEST1-3, "sample data") with holdings and daily bars into its throwaway data folder, so portfolio panels are checked with data, not only empty (--no-sample turns it off).

Checked: 581 Python tests, node tests, tsc, build, UI audit of 76 screens with test holdings, no problems. Not checked: live Tailscale. Left as is: the Vite dev/preview origins stay allowed (the dev proxy sends them).

# December 4, 2026 — private data stays on the device, imports keep your alert choices, dark-mode markers

Preference sync no longer uploads things the app says stay on this device (private ticker notes, market pins, muted publishers, concentration limit, recent searches); copies an older build uploaded are no longer served or exported (left in the database, not deleted). Preferences are restored from the service once per device, so a setting you clear stays cleared. Importing an old Folio now keeps a default alert type you had switched off. In dark mode, status dots, bars and markers across News, Analysis, Updates, Portfolio exposure and the sidebar are visible again; quick search, saved news views, pinned companies and the quote preview use the same dark palette as the rest of the app; the Options lab line is readable. The watchlist "Today" empty text wraps inside its cell, and the market breakdown shows "No intraday data" again.

Checked: 581 Python tests, node tests, tsc, build, UI audit of 76 screens with no problems, generated dark CSS for the changed rules. Not checked: exposure bars with real holdings; a preference changed on one device no longer reaches a device that has already synced once.

# December 4, 2026 — UI check covers Settings tabs and quick search

The /verify-folio screen check now also opens every Settings tab and both quick-search tabs (76 screens instead of 44, each at 1280 and 380 px in dark and light), and fails if one of them is missing. It found one problem: the grey detail line under quick-search results was just below readable contrast in light mode; it is now darker.

Checked: 579 Python tests, node tests, tsc, build, UI audit of 76 screens with no problems.

# December 4, 2026 — dark-mode chart colours, phone top bar, tidier panels

In dark mode the allocation and alert bars, the 52-week marker and the Compare legend swatches are now bright and match their chart lines (they were nearly invisible). On phones the top bar no longer squeezes the page name to one letter (the page title below still names it), header buttons such as the digest range toggle stay compact, the Compare ticker list scrolls instead of growing to 1,500px, and the cooldown hour fields match other inputs. The alert strip is hidden when there were no alerts. Shared number, money and percent formatters replace five copies.

Checked: 579 Python tests, node tests, tsc, build, UI audit of 44 screens with no problems, dark CSS output for the new colours. Not checked: Quick search Everything tab and Settings sub-tabs at 380px by eye.

# December 3, 2026 — honest day moves, safer restore, backups shown correctly, screen-reader fixes

A data review of rounds 1–8 found and fixed: Movers 1D, breadth and Groups today no longer count a ticker whose last price is older than the newest session as moving today, and portfolio allocation's "as of" is now its oldest price; year-to-date needs a late-December close from last year; restoring a removed holding keeps older archived rows; Settings now says backups are taken at each start (it said Off), and the Local backups panel lists and checks the dated daily copies too; history dates show your local day. Status messages such as Saved, Copied and Backup check passed are now announced by screen readers.

Checked: 579 Python tests, node tests, tsc, build, UI audit of 44 screens with no problems. Not checked: a real screen reader; stale-move handling against a live feed.

# December 3, 2026 — faster first load, return and backup fixes

Panels that are not on the Overview now load when their view opens: the main script is 528 KB instead of 586 KB (160 KB gzip instead of 177 KB). Service features moved to Settings > Data & privacy. Fixes: a crashed backup no longer blocks the next day's backup; year-to-date returns only use a close from last year; 1-week to 1-year returns and movers show no value when saved history has a long gap, instead of measuring across it.

Checked: 575 Python tests, node tests, tsc, build, UI audit of 44 screens with no problems. Not checked: lazy panels appearing a moment late on a slow machine; a market closure longer than about 3 trading days now blanks the 1-week value.

# December 3, 2026 — market session chip, service capabilities, search tab, one alert-label list

The top bar shows the **market session** (open, pre-market, after hours, closed, with ET times) from `/api/market/session`, or "Session hours unavailable" when no exchange calendar is installed. Settings lists **which optional service features are available** (push, article reader, PDF text, market calendar, local AI, auto backup) and why one is missing. Quick search has a real **Everything** tab. Alert-rule labels now come from one map, tested against the backend kinds; "Daily move" reads "(%)" everywhere.

Checked: pytest, node tests, tsc, build, UI audit of 44 screens with no problems. Not checked: the chip with a real exchange calendar; the capabilities panel shows under every Settings tab.

# December 3, 2026 — search everything, Folio notes and tags, removed holdings, event history

More service features get a screen (no backend changes): **Search everything** with saved searches under the quick search; a **Saved in Folio** note and tags on the company page (stored by the service, so backed up and in the notes export, unlike the device-only private note); **Removed holdings** with Restore on Portfolio; and **Saved event history** (headlines and filings, newest first, Load older) on Events.

Checked: the Python suite, the frontend suite, type check, build and the UI audit over 44 screens (1280px and 380px, dark and light) with no problems and no low-contrast hits. Not verified: saving notes and searches, the 50-search limit and restoring a holding against a running service with real data.

# December 3, 2026 — screens for history, CSV import, archive, alert digest, cooldowns, source health

Service features that had no screen now have one (no backend changes): **Portfolio** value over time (gaps in saved history stay breaks in the line); **Settings > Data & privacy** watchlist CSV import (dry run first, Import now applies), archived tickers with Restore and bulk archive with confirm and Undo; **Alerts** digest by day; **Settings > General & alerts** cooldown hours per alert kind; **Settings > News & sources** source health and data age. The notes export now still downloads this device's private notes when the service cannot be reached. Grey helper text on the newer panels was darkened, and the UI audit now reports no low-contrast text on any screen.

Checked: 572 Python tests, the frontend suite, type check, build, and the UI audit over 44 screens (1280px and 380px, dark and light) with no problems and no low-contrast hits. Not verified: the CSV import, bulk archive and undo, and cooldown saves against a running service with real data.

# December 3, 2026 — groups today, notes export

**Service (additive):** `/api/groups/performance` (average day change per group over priced watching tickers, best and worst; null when none priced) and `/api/notes/export.md`.

**UI:** a Groups today card on Overview, and Export notes (Markdown) in Settings > Data & privacy. The export also includes the private per-company notes kept in this browser; they are added in the browser and never sent to the service. Two new 52-week alert kinds were built and then removed, since the existing 52-week high and low rules already cover them.

Checked: the Python suite, the frontend suite, type check, build and the UI audit over 44 screens (1280px and 380px, dark and light) with no problems. Not verified: the Groups card with real prices, and the notes download in the desktop apps.

# December 3, 2026 — returns, compare and upcoming for holdings

**Service (additive):** `/api/instruments/<SYMBOL>/returns` (1W, 1M, 3M, YTD and 1Y from saved daily closes; null when there are not enough bars), `/api/compare` (2 to 5 tickers indexed to 100 at each one's first saved close in the window; only dates with a saved bar, gaps stay gaps) and `/api/portfolio/upcoming` (saved events in the next N days for tickers with a holding).

**UI:** a Returns row under the 52-week range on the company page, a Compare chart on Portfolio (pick 2 to 5 tickers, 30 to 365 days; a gap over 5 days breaks the line), and an Upcoming for your holdings list.

Checked: 569 Python tests, the frontend suite, type check, build and the UI audit over 44 screens (1280px and 380px, dark and light) with no problems. Not verified: the compare chart and returns with real saved bars, and the chart lines in dark mode.

# December 3, 2026 — movers, week ahead, diagnostics, backup check

**Service (additive):** `/api/watchlist/movers?window=1d|5d|1m` (watching tickers only; 5d and 1m compare saved daily closes, too few bars counts as unpriced), `/api/calendar/week` (next seven days, every day listed), `/api/diagnostics` (counts and versions only; a planted key never appears in it) and `/api/backups/<name>/check` (opens a snapshot read-only and runs a quick integrity check; only exact `folio-YYYYMMDD.sqlite3` names).

**UI:** a Movers card on the Market screen with 1D, 5D and 1M, a Week ahead card on Overview, Copy diagnostics in Settings > Data & privacy, and a Check button on each local backup.

Checked: 565 Python tests, the frontend suite, type check, build and the UI audit over 44 screens (1280px and 380px, dark and light) with no problems; light mode still shows one low-contrast paragraph hint per main screen (not traced to this round). Not verified: the new cards with real prices and events, and Arrange-panels does not cover the Movers card.

# December 3, 2026 — allocation, 52-week range, alert strip, breadth, backups

**Service (additive):** `GET /api/portfolio/allocation` (weight by group over priced holdings only; unpriced ones are listed, never valued), `/api/instruments/<SYMBOL>/range` (52-week high and low from saved daily bars, empty under 20 bars), `/api/alerts/stats`, `/api/market/breadth` (watching tickers only), `/api/export/holdings.csv` (blank, never zero, when a price is missing; formula-safe cells) and `/api/backups`. The service now takes one SQLite snapshot per day at start into `<data dir>/backups/` and keeps the newest 7. A failed snapshot never stops startup. Cost basis in the CSV is the total, not per share.

**UI:** Portfolio allocation bars and Export holdings CSV, a 52-week range bar on the company page, a 30-day alert strip with kind chips, an Up/Down/Flat chip on the Market screen, and a Local backups list in Settings > Data & privacy. Any failed request shows an empty state. A failed Claude-window notification is now retried once on the next refresh.

Checked: 555 Python tests, the frontend suite, type check, build and the UI audit over 44 screens (1280px and 380px, dark and light) with no problems; one low-contrast hint on the new empty-state text was fixed afterwards. Not verified: the new panels with real holdings and prices, and the backup on a real Windows or Mac install.

# December 3, 2026 — Windows installer now carries the service

The Windows installer bundles the Folio service (same staged `folio-monitor` folder as the Mac app, plus the `tzdata` package Windows lacks) and starts it on launch with the PC's own Python 3.11 or newer, data in `%APPDATA%\com.wright.folio\data`. If a monitor of the same version already answers on port 8766 (your own launcher), the app uses that and its data and starts nothing. Without Python the app shows a plain message asking for it. The Tauri command is renamed `start_local_monitor`; the launcher script gained Windows flags (no console window, detached). The workflow lists the built installer with 7z and fails if the service files are missing; the latest run passed with `folio-monitor/backend/...` present (the first two runs caught a flattened folder layout, now fixed). Not verified: a real Windows install and first launch (the Rust code type-checks for the Windows target only).

# December 3, 2026 — notes, search, history, Market screen and chart tools, setup checklist

**Service (additive):** per-ticker notes and tags, saved searches, `/api/search` over tickers, notes, events and alerts, an alert digest by day and kind, a portfolio value history built only from saved closes (any date with a holding missing a close is a gap, never filled), watchlist CSV import (dry run first, new tickers added unconfirmed, existing ones untouched), a source-health summary with plain-language reasons, a data-freshness report, bulk archive and restore with undo, per-kind alert cooldowns, `since` cursors on alerts and event history, and ETag on more list endpoints. `portfolio.oldest_price_at` reports the oldest price behind the totals. Fixes: concurrent restore and import apply are now atomic under the store lock, imported push and SEC-contact settings are listed as warnings in the preview, a colliding feed id is skipped instead of counted as applied, and old-database import is bounded per table.

**Market screen and charts:** market-hours countdown (regular hours only, holidays unchecked), comfortable or compact spacing, pinned tickers strip, copy-as-CSV for movers, a local publisher mute list, a reduced-data mode that refreshes three times less often, a strongest and weakest line on the sector breakdown, and a 7-day stories-per-publisher column on News. The chart remembers its range, style and overlays, and gains a log scale, copy image, copy point, and a compare line drawn from saved daily bars only (gaps stay gaps).

**App shell:** a setup checklist on Overview that ticks only what Folio can see (price keys saved, a confirmed company, a holding, a notification test shown or sent), a since-you-were-last-here summary, a private note per company stored on this device only, copy a holding summary as Markdown, a user-set concentration limit on Portfolio exposure, event countdown chips, a quick-search Actions tab, a snooze-until-date picker, collapsible alert days, undo for deleted rules and manually added events, an unread count in the tab title, and a print view for the calendar agenda.

Checked: 545 Python tests, the frontend suite, type check, production build and the UI audit over 44 screens (1280px and 380px, dark and light) with no problems; the new code was written without running tests and then verified once together, with one fix needed (the server's ETag code assumed a request on the handler). Not verified: the new controls with real data in a browser, keyboard shortcuts, the compare line and log scale on real bars, and real Mac or Windows PCs.

# December 2, 2026 — move your data from another Folio; prices on a fresh install

**Move your data:** Settings > Data & privacy has **Move your data from another Folio**. **Export** downloads `folio-export-<date>.json` with every ticker of every status (including sold and archived), groups, holdings, alert rules, feeds, settings and saved UI presets. **Import from a file** and **Import from an old database file** (desktop installs; the service opens the old `.sqlite3` read-only and never writes to it) both show a preview first (counts, skipped items with reasons, warnings) and apply only when you press **Import now**, all or nothing in one transaction. Import never deletes anything; a verified local company or an existing holding is kept unless you tick the overwrite option; the replaced holding is archived. Provider keys, the access key, sessions and push subscriptions are never exported or imported, so Alpaca keys must be re-entered in Settings > Market data.

**UI presets travel with the data:** layout choices, view presets and similar `folio-*` browser settings are now also saved in the database (`ui_presets`, additive) and restored on a new install for any key not already set there, with a reload banner. Presets that look like secrets or decide where the app sends requests (`folio-server`, session, url, origin, host, auth) are never stored or synced. Imported feeds must be public HTTPS addresses for a ticker on this monitor, like the normal feed route.

**Prices on a fresh install:** with Alpaca keys saved, the service now requests the market references (SPY, QQQ, SMH and the sector funds) even before any company identity is confirmed, and Settings > Market data > Alpaca has **Test connection**. Portfolio today's change uses the last daily close when a quote is from a newer session, and the summary says how many holdings are priced from a quote that is no longer current.

Checked: 513 Python tests, the frontend suite, type check, build and the UI audit over 44 screens (1280px and 380px, dark and light); the import and export were also exercised over HTTP between temporary services, including a read-only import from an old database file that was byte-identical afterwards. Not verified: with a real old Folio database and real Alpaca keys, and on a real Mac or Windows PC.

# December 2, 2026 — notifications setup, desktop build fixes, service extras

**Notifications:** Settings has a **Notifications** section (`NotificationSetup`) that detects where Folio is running (desktop app, browser or the Claude window), shows the real permission state, turns notifications on, sends a test and says exactly what happened. It reports "shown" only when the browser confirmed it; the desktop app and the Claude window can only report "handed to the system" (the Tauri plugin always reports permission as granted, so the real macOS or Windows switch cannot be read) and the section says so, with macOS and Windows troubleshooting steps. In the Claude window, alerts go through `osascript` on macOS or a PowerShell toast on Windows. The desktop app also gained a tray unread count, a single-instance lock (new Rust crate `tauri-plugin-single-instance`), a crash log, a `send_test_notification` command and ad-hoc signing on macOS.

**Desktop build:** `.github/workflows/desktop.yml` now runs on demand from any branch (and on `v*` tags) with Node 22 and pnpm 10 to match the lockfile, runs a preflight (`scripts/desktop-preflight.mjs`) before the Tauri build, and uploads the macOS dmg and app archive and the Windows installer. START-MAC.md and START-WINDOWS.md have first-run steps (unidentified developer, SmartScreen, notification permission, Python 3.11+). The Windows installer still has no bundled monitor on purpose: starting one at sign-in could create a second, empty database beside your own. Nothing here has been built or run on a real Mac or Windows PC.

**Service:** `GET /api/capabilities`, `GET /api/market/session`, `GET /api/export/full` (no credentials, keys or sessions) with `POST /api/import/validate` (dry run, writes nothing), removed holdings can be restored (`position_archive`, additive), opt-in daily backup rotation (`FOLIO_AUTO_BACKUP_KEEP`), ETag and gzip on `/api/state`, a slow-request log without tickers or bodies, `synchronous=NORMAL`, a `code` field on every error, a startup self-check, and a broken push key no longer stops the service starting. Market session state reads "unavailable" until `exchange_calendars` is installed: it is imported but not listed in `requirements.txt`.

Checked: Python, frontend, type check, build and UI audit (see the verification run below this session's entries). Not verified: any notification appearing on a real Mac or Windows PC, the installers, the new workflow on GitHub, and the new screens with real prices and holdings.

# December 2, 2026 — simpler shell, calmer Overview, sortable portfolio

**Shell:** pages are titled by their name (the tagline headings and repeated eyebrow are gone) and the browser tab shows the section. The sidebar privacy card became a Keyboard shortcuts button; press **?** anywhere for the list. Sidebar groups now come from your saved groups (they were a fixed list) and the More tools / groups / pinned open-or-closed choice is remembered. The duplicate Market screen button and Private pill left the top bar.

**Overview:** the decorative welcome banner is replaced by four facts: portfolio value (with how many holdings are priced), today's change, alerts to review and the next confirmed event. Sector breakdown and heatmap moved below the dashboard.

**Portfolio:** summary row (market value, today's change, total profit/loss, holdings priced); table gained a Day change column and sortable Company/Value/Day change/Total P/L/Weight headers, plus a filter for holdings with or without a saved price. Everything is computed from saved prices only; partial coverage is labelled and unpriced holdings show "No saved price". Zero shares still removes the holding (the company stays on the watchlist). On 380px the company column stays in view.

**Settings:** a search box shows every matching panel across tabs; Data & privacy starts with where your data lives. Lazy pages show a skeleton while loading.

Not done: the Notifications section in Settings (waits for `NotificationSetup`); quick search already had recents and section jump.
# December 2, 2026 — Market screen: status bar, views, wall display

**Market screen (`?view=screen`):** a data-status bar states freshness once (prices current, no recent prices or no saved prices, feed, newest price time and age, current quote count, regular-hours clock with holidays not checked, when the monitor last answered, and a connection-lost state); per-tile and per-row source/time lines now appear only when a reading is older or a daily close. Overview, Movers, News and All panels views (keys 1-4, remembered in validated local storage; Overview lists the breakdown first, then movers, news, alerts, upcoming); mover and panel filters sit in collapsed rows that open with `/` and Ctrl/Cmd+K; a Today / 5 sessions switch on the sector breakdown (5 sessions uses only each tracked fund's saved daily-bar return, otherwise an explicit gap row); a Wall display (`W` or `&wall=1`) with large type, panels that rotate every 20 s (pause, step, wake lock when the browser allows it, Esc to leave) and a Full screen button (`F`); a loading skeleton and a clear could-not-connect state; compact header with a More menu; tabular numbers. Nothing is estimated; missing data stays missing.

# December 2, 2026 — News read and saved marks, alert bulk actions and snooze

**News (Market feed):** each story can be marked read or unread and saved. The marks are kept by the service (new additive `story_flags` table and signed-in `GET /api/stories/flags`, `POST /api/stories/flag` and `POST /api/stories/flags/read-many`; existing databases gain the table without touching any row), and the Save button also keeps the existing local list. There are Unread and Saved chips, **Mark visible as read**, keyboard keys (j/k move, o open, s save, m read) with a visible hint, a **Since you last looked** divider based on a time stored only in this browser, CSV export of the visible stories (shown fields only, spreadsheet-formula guard), a per-publisher count of the listed stories, and a filtered-empty state that names the filters hiding everything and clears each in one click. If the service lacks the flags endpoints the read and saved controls hide with a note.

**Alerts:** snooze presets (1 hour, until the next market open, 1 week) and **Clear snooze**; bulk **Mark shown read** and **Snooze shown…** with an Undo bar and a confirmation above 25 alerts; CSV export of the shown alerts; day headers with unread counts; per-type unread counts; keyboard keys j/k, e and s. **Send test** notification now reports what will and will not be delivered (push dependency, push off, no registered device, quiet hours) and never claims delivery. "Until the next market open" ignores market holidays.

Not built, and why: a per-company alert mute (the rules model is enable-only and cannot express a mute without a schema change) and a "rule that fired" view (alerts do not record which rule fired, and Folio will not guess).

Checked: 472 Python tests, the frontend suite, type check, build and the UI audit over 44 screens (1280px and 380px, dark and light) with no problems; the flags endpoints were also called against a real service on a temporary data folder. Not verified: the new News and Alerts controls with real stories and alerts in a browser (the test service has none; News was exercised with a labelled mock), keyboard shortcuts and the confirmation dialog, and real push delivery.

# December 2, 2026 — sector prices, older alerts and stories, service details

**Sector ETFs are now priced by the service**, separately from the SPY/QQQ/SMH Backdrop set: the 11 sector funds are collected through the existing quote and daily-bar collectors into the existing tables (no schema change) and appear in `/api/state` as `sector_benchmarks`; Market Breakdown uses them for funds that are not on the tracked list. A missing price stays missing. This has not been seen with real Alpaca or Massive data yet.

**Alerts and news:** Alerts can **Load older alerts** past the 500 in the snapshot (`/api/alerts`, filterable by kind), and News has an **Older saved stories** panel for stories past the newest 1,000, using the archive's snapshot and a cursor of the oldest loaded story minus one second, with Whole market / My stocks, ticker, publisher and search filters and a count for repeated links. `GET /api/events/history` pages older headlines and filings. Ticker tags there are Folio's own text matches: the data carries no relevance score, so the 0.3 relevance rule is not applied.

**Service and freshness:** Settings has a **Service details** panel (`/api/health/details`; unrecorded values read "not recorded"). The UI now uses the service's `fresh` flag instead of recomputing from the browser clock in the strip, Market screen and movers. `python -m backend.server --check` reports integrity, migrations and row counts without creating a database, SIGTERM now shuts down cleanly, startup logs the schema version, and rate-limit and server errors from sources say which side is at fault.

**Interface:** mover rows have sparklines, the Alerts switches and Events checkboxes reach 24px, the watchlist table has a caption, "No intraday data" says why in visible text, the chart live region no longer announces every pointer move, and the Events toolbar and breakdown rows fit at 380px.

Checked: 466 Python tests, the frontend suite, type check, build and the UI audit over 44 screens (1280px and 380px, dark and light) with no problems. Not verified: real market data, screen-reader behaviour, and the new Older stories and Load older alerts against real archives.

# December 2, 2026 — Market Breakdown, charts, accessibility, API hardening

**Market Breakdown** now shows the 11 sector ETFs (XLK, XLC, XLY, XLF, XLV, XLI, XLE, XLP, XLU, XLB, XLRE) as bars of change from the previous close on the Market screen, Overview and Analysis; clicking one opens its chart. A fund with no saved price reads "No price data", and a fund that is not tracked says so. Nothing is zero-filled. Only XLU is in the seed universe, so the others show as not tracked until they are added. A new **Most active** panel ranks saved share volume without mixing one-exchange snapshot volume and consolidated daily volume. Intraday sparklines now appear in the holdings and watchlist tables and in Market Backdrop, with explicit loading, error, "No intraday data" and stale-refresh states. The opened chart shows key stats, a previous-close line, keyboard readout and CSV/PNG export of the data shown.

**Interface:** sortable and copyable tables, freshness chips and timestamps, a per-panel error boundary, calendar keyboard navigation, polling that pauses in hidden tabs, focus rings that stay visible in dark, forced-colors and print layouts, and a fix to the dark-theme generator so one dark variant of a class no longer removes the dark styling of the ordinary class.

**Service:** new signed-in `/api/health/details` and `/api/alerts` (paged), bounded `limit` on history and intraday, `fresh` and `age_seconds` fields on readings (a future-dated reading is never fresh), `--verify-backup`, safer backups, additive indexes, JSON errors, unsigned requests refused before their body is read, and a fix for `/api/research/move/iex-contexts`, which raised ImportError on every valid request. The market-evidence list no longer drops current stories when many future-dated items are saved.

Checked: 453 Python tests, 198 frontend tests, type check, production build, and the UI audit over 44 screens (1280px and 380px, dark and light) with no overflow, bright surface or low-contrast text. Not verified: real market data (the test service has no prices, so the new market UI was exercised with test-only mock responses), Windows high-contrast and printing in a real dialog, and the GitHub Actions UI-audit job.

# December 2, 2026 — readable muted text in light mode

Light-mode secondary text (labels, table headers, footers, timestamps, group chips, calendar days, `--muted`) is darker so it meets WCAG AA: 4.5:1 for normal text, on panels down to the tinted `#f3f5ee`. Each failing text color was darkened only as far as the threshold, with the same hue, so muted text is still clearly lighter than primary ink. Colors that already passed, placeholders, disabled states and text on the dark welcome banner were not changed. A few chips on tinted backgrounds (avatar, ticker logos, quiet-hours card, calendar view switch) were tuned against their own background. Dark mode follows automatically through `scripts/dark-theme.mjs`; `src/dark-mode.css` gains overrides for calendar day numbers and the welcome banner's date and back card, which the generator either left without a dark color or dimmed.

The verify-folio audit now treats an opaque gradient background as its average color, so text on the welcome banner is measured against the banner instead of the page.

Checked with `/verify-folio`: low-contrast text went from 47/37/30/23/18/18/18/14/4 (overview, analysis, watchlists, events, alerts, settings, portfolio, news, market screen) to 0 on every screen, at 1280px and 380px, in light and dark. No overflow or bright-surface problems. 423 Python tests passed (8 skipped), 100/100 frontend tests passed, type check and build passed. Not verified: screens that need live prices or AI results, since the audit runs with no market data.
# December 2, 2026 — tooling, tests, docs and CI

No change to the app itself; this session hardened the checks around it.

The Claude desktop bundle now has a checker, `claude-desktop/check-bundle.mjs`, run at the end of `build.mjs` and `build.sh` and by `/desktop-release`. It fails the build when `index.html` lacks the artifact manifest or shell script, when `folio-src/manifest.json` omits `backend/server.py` or `requirements.txt` or has a version that does not match the bundled files or the working tree, when `bridge.py.txt` is missing, when the CSS has no `html[data-theme=dark]` rules or contains `invert(`, when a lazy script chunk is missing, or when any data, database, key or `.env` file is inside `pub/`. It also prints a size report against the publish limits (the current bundle is 88 files, 2.10 MB).

Tests added: `tests/hooks.test.mjs` for the Claude Code hooks, `tests/check_bundle.test.mjs`, `tests/verify_script.test.mjs` and `tests/git_hooks.test.mjs`. They exposed holes in `protect-data.mjs`, now closed: `provider-credentials.json` and `vapid-private.pem` (outside a `data/` folder on macOS) were not protected, and `rm -rf data`, PowerShell `Remove-Item`/`Set-Content` and node/python write one-liners were not caught. `edit-check.mjs` no longer writes `__pycache__` beside edited files.

`verify.mjs` gained `--changed [BASE]` (checks chosen from the changed files), `summary.md`/`summary.json` in `--out` (also appended to the GitHub job summary) and exit code 2 for "the UI audit could not run". `pnpm run test:frontend` now sets `TZ=America/New_York` itself (it failed in other time zones); new scripts include `test:all`, `verify`, `verify:quick`, `verify:changed`, `check:bundle`, `build:desktop` and `hooks:install`. `scripts/install-git-hooks.mjs` installs a pre-commit line-ending check and a pre-push `verify --changed --quick`. `scripts/check-line-endings.mjs` found `scripts/Open-Folio-Windows.cmd` stored with mixed endings; it is now LF in the repository and CRLF on a Windows checkout through `.gitattributes`.

CI (`checks.yml`) now has three jobs: the existing tests/build plus a line-ending check, a UI audit that uploads screenshots when it fails, and a Claude bundle build and check that uploads `pub/`. New docs: `docs/ARCHITECTURE.md` and `docs/DEVELOPMENT.md`. README corrections: Node 22 and pnpm 10 are enough (it said Node 24 and pnpm 11), the view list was incomplete, and "no automatic earnings calendar" ignored the issuer calendar collectors.

Verified here: 423 Python tests passed (8 skipped), 134 frontend tests passed under `TZ=America/New_York` (and under `TZ=Asia/Tokyo` through `pnpm run test:frontend`), TypeScript build and Vite build passed, `node claude-desktop/build.mjs` exited 0 with the bundle check passing, and `verify.mjs --ui-only` passed with no UI problems. Not verified: the GitHub Actions workflows were not run (the YAML parses and each command was run locally; the Playwright install step in the UI job was not), and the hooks installer was only exercised in temporary repositories, not in this clone.

# December 6, 2026 — authenticated live price push

- Connected accepted Alpaca WebSocket quote batches to the browser with an authenticated, bounded server-sent-events route. The UI merges per-symbol quote updates locally and keeps state snapshots for portfolio totals and recovery. The stream ends on session revocation/expiry and closes cleanly on disconnect or app shutdown.
- TypeScript/Vite production build passed (1,766 modules); Vite reported a 513.86 kB main JavaScript chunk advisory. Python syntax compilation passed for the changed stream/server modules. No tests were run.
- The active Windows service, saved Alpaca connection, and browser stream have not been runtime-verified; no service was restarted. C: has about 1.08 GiB free. D: is not mounted. No new package or third-party source code was added; the transport uses the standard Fetch API, Python standard library, and published SSE protocol.

# December 6, 2026 — persist article screenshot sets locally

Article screenshots can now be explicitly saved in browser IndexedDB and restored when the screenshot section is reopened. Captures are keyed by article origin and ID, stay in the current browser profile, and are limited to 25 MB per article and 100 MB total. Saving is opt-in; old captures are never evicted automatically, and the user can remove a saved copy from the same article. The reader loads saved sets only when that section is opened, avoiding storage reads for every News card. A changed title or refreshed article timestamp marks a restored image set for review. Dark mode now applies a compensating image filter to counteract Folio's page-wide theme filter.

No package or external endpoint was added. `npm run build` passed (TypeScript and Vite, 1,760 modules). No tests or browser/runtime checks were run; IndexedDB behavior and screenshot color fidelity still need a desktop runtime check. The main JS bundle is 507.13 kB and retains Vite's >500 kB advisory. C: had about 2.67 GiB free after the build; D: was not mounted. No service was started or restarted.

# December 6, 2026 — indexed News archive search (v12)

- Added a built-in SQLite FTS5 candidate index over event symbols, titles, excerpts, sources, and saved article text. Existing escaped `LIKE` checks remain authoritative, so FTS only narrows candidates and does not change substring/punctuation matching. New event, feed-text, and publisher-page writes update the index with database triggers; the first startup builds it from saved rows once.
- FTS5 is optional at runtime. A Python/SQLite build without FTS5 falls back to the original search. The local system SQLite capability probe reports FTS5 available (3.45.1), but the Folio service did not run, so the existing database migration and search latency are not verified.
- This reuses SQLite's built-in FTS5; no extra package or public endpoint was added. News article access remains subject to publisher rules. The active service was not restarted and no private data was changed.
- `python -m py_compile backend/research/engine.py` passed. No automated tests or browser checks were run in this increment. C: showed 2.76 GiB free; D: was not mounted. The previous port check found no listener on 8765/8766.

# December 6, 2026 — after-hours move context and export addendum

- Added an after-hours comparison to the company detail and Market Screen company drawer. It requires a fresh quote after the verified XNYS close, the same ET session date, the same selected feed, and that feed's saved final regular-session one-minute bar. The UI explicitly labels the baseline as a saved one-minute bar, not the official consolidated close; unsupported or missing data stays unavailable.
- Added a validated `limit` option to `/api/intraday/{symbol}` (1–2,000; existing default remains 390). The two company-detail views request 700 recent bars so evening after-hours activity is less likely to evict the close reference.
- No new package, external data endpoint, or scraper was introduced. Updated the code map, side-build audit, and a separate v10 export with an explicit omissions/verification ledger.
- `python -m py_compile backend/server.py` passed. `npm run build` passed (1,759 modules); Vite emitted a large-chunk advisory for the 501.37 kB main JS bundle. No tests were run. Port 8766 had no listener, so live service and browser behavior remain unverified; nothing was restarted.
- C: had 2.81 GiB free. D: was not mounted, so its reserve could not be checked. The export excludes private databases, credentials, models, installed environments, logs, and runtime state.# December 5, 2026 — refreshed portable Mac package

Created `Folio-Mac-Portable-2026-12-05-Updated.zip` from the current backend and production frontend. The archive has 117 entries, passes ZIP integrity, contains matching server, discovery code and frontend index, and gives the Mac launcher executable permissions. It excludes private data, credentials, installed dependencies and model weights. SHA-256: `4755e164c68f2e67825d8c14abfd8e8ada711afbc7d4eda894bab92cb1a461c0`. The portable package is not a native installer; it requires Python 3.11+ and a Mac runtime check. Its Mac data and AI setup are separate and do not require Windows D:. The full tracking suite passed 62 tests with one skipped after the fixture repairs.

# December 5, 2026 — verify VCX identity and repair stale tracking checks

Fundrise's listing announcement and the fund's SEC shareholder report confirm that the Fundrise Innovation Fund began NYSE trading as VCX on March 19, 2026. The existing VCX listed-fund identification is correct; setup now includes those two primary references in its identity sources. Existing private data and holdings were not modified. These are reference links only and are not new polling endpoints.

The broader tracking suite initially reported an NVIDIA calendar fixture whose event was now past and an outdated expected count of seeded research feeds. The fixtures were updated to use a future date and the current 10-feed count; the two repaired checks and the VCX identity check passed. The earlier full run had 62 checks with one failure, one error, and one skip; a complete rerun was not performed. The monitor was not restarted and existing saved instrument metadata is not automatically rewritten by this source change.

# December 5, 2026 — live monitor compatibility notice

The monitor health response now exposes an API revision. The frontend checks it and displays an update notice when connected to a monitor without the current revision. This distinguishes an updated frontend from an older backend even when both share Folio's existing version and article-reader version. No external code, package, or public endpoint was added.

The browser reached the existing monitor at `127.0.0.1:8766`; its health response reported network monitoring enabled and article-reader version 3, but the new Useful-leads API returned Not found. After the frontend build, the live dashboard displayed the older-monitor notice. The dashboard reported AI waiting for the configured D: model. The existing service and database were not restarted or modified for this check. Worker tests passed (4); TypeScript and Vite production build passed. The updated backend has not been activated.

# December 5, 2026 — discovery worker cycle health

Each of the three discovery workers now reports cycle timing and repeated unhandled failures through the existing redacted health snapshot. A discovery worker continues its scheduled loop if both a poll and the attempt to record its error fail. Schedule checks can complete without a provider request, so a running worker is not evidence of a reachable source or fresh news. No external code, package, or public endpoint was added.

The focused worker and discovery suites passed 19 checks, including an error-reporting failure case. TypeScript and the Vite production build passed. The running monitor was not restarted; activation is unverified. C: had 3.76 GiB free and D: was not visible at the start of this change.

# December 5, 2026 — discovery and grouped news verification

The combined discovery and news-reading suites passed 24 checks. New regression cases cover filtering saved discovery search by rating before pagination and retaining an older Useful lead while expiring an older unrated lead. These checks use temporary databases; the running monitor was not restarted or verified. No external code, package, or endpoint was added.

# December 5, 2026 — correct shared tickers for identical article links

News archive shared-ticker associations are now keyed by saved event ID instead of article URL. When two company records have the exact same URL, each correctly lists the other company's ticker instead of receiving the last record's associations. This fixes a duplicate-story display error without changing source records or inferring market impact. No external code, package, or endpoint was added.

The focused news-reading suite passed all 9 checks, including a new identical-URL regression case. Python syntax compilation passed. The running monitor was not restarted; activation is unverified. C: had 3.76 GiB free and D: was not visible at the start of this change.

# December 5, 2026 — search discovery archive by rating

Saved discovery search accepts a rating filter across the complete archive, before pagination, and displays each result's saved rating. Page requests retain the original query and rating. It reuses existing records and the authenticated local search endpoint; no public endpoint, package, or external code was added.

Python syntax compilation, TypeScript checking, and the Vite production build passed. Tests were not run. The running monitor was not restarted and this feature is not verified in the live app. C: had 3.76 GiB free and D: was not visible at the start of the change.

# December 5, 2026 — grouped source health

The Settings health snapshot groups saved source status counts into discovery, SEC, company feeds, research/topic feeds, prices, and calendar/macro areas. It labels partial, paused, and failed checks as needing attention and notes that saved states can include disabled or historical sources. The diagnostic export still omits source identities and private details. No source, package, or public endpoint was added.

Python syntax compilation, TypeScript checking, and the Vite production build passed. Tests were not run. The running monitor was not restarted and this view is not verified in the live app. C: had 3.77 GiB free and D: was not visible at the start of this change.

# December 5, 2026 — read Useful leads in Folio

The Useful leads archive view can filter its loaded links by title, publisher, or preview and open one at a time in the existing source reader, with the same publisher access checks and local AI controls as other saved leads. Removing a Useful rating from the main lead list removes that item from the loaded Useful view. No external code, package, or public endpoint was added.

Python syntax compilation, TypeScript checking, and the Vite production build passed. Tests were not run. The running monitor was not restarted and this feature is not verified in a running app.

# December 5, 2026 — useful leads across the archive

Background discovery now offers a direct, on-demand list of up to 1,000 most recently rated Useful leads across the saved archive. It uses an authenticated local API and validated original public URLs; the list remains explicitly labeled as search results needing verification. The user can refresh the list after changing ratings. No new public endpoint, package, or external code was introduced.

Python syntax compilation, TypeScript checking, and the Vite production build passed. Tests were not run. The monitor was not restarted and the feature is not verified in a running app. C: had 3.79 GiB free and D: was not visible at the start of the check.

# December 5, 2026 — retain useful discovery leads

Discovery cleanup now protects up to the 1,000 most recently rated Useful leads from the normal 90-day and overall capacity eviction, while keeping the total lead limit at 25,000. Other leads retain the existing age and capacity policy. Changing or clearing a Useful rating removes this protection. The background discovery screen explains the policy. No source, endpoint, package, or external code was added.

Python syntax compilation, TypeScript checking, and the Vite production build passed. Tests were not run. The running monitor was not restarted and activation is unverified. At the start of this change C: had 3.48 GiB free and D: was not visible.

# December 5, 2026 — protect transcript drafts during public imports

Public transcript reads now open a separate preview and require an explicit **Replace draft with this text** action. The company selector is disabled during the read so a delayed response cannot be assigned to a newly selected company. The preview labels a truncated public page. This reuses existing code and adds no package or external endpoint. Python syntax, TypeScript, and the Vite production build passed. Runtime activation was not verified and the monitor was not restarted. Tests were not run.

# December 5, 2026 — review public earnings transcript leads before saving

Reports → Earnings call transcripts can load a user-selected public transcript page or PDF into the editable draft. The text remains unsaved until the user explicitly chooses Save or Save and analyze. Reads use Folio's existing public-HTTPS validation, redirect checks, robots policy, and host pacing. PDFs are limited to 5 MB, 100 pages, and 118,000 extracted characters; scanned-only and encrypted PDFs remain unavailable without manual OCR/unlocking. The existing `pypdf` dependency handles text extraction; no package or public endpoint was added. Manual paste/upload remains available when publishers block access.

Python syntax compilation, the TypeScript check, and the Vite production build passed. No tests were run because the user did not request them. The live monitor was not restarted, and its behavior is not confirmed active. C: had 1.58 GiB free; D: was absent. The source-only supplement and continuation addendum were exported separately.

# December 4, 2026 — safer Windows startup when the default port is unavailable

Updated the guarded Windows launcher to reuse a healthy Folio service when found, then try ports 8766, 8767, 8768, and 18766 in order for a new service. It does not use 8765, which Folio reserves for the separate Reflexio bridge, and it does not start a second monitor when all candidates are unavailable. The README and Windows setup guide describe the selected URL. No packages or external endpoints were added.

The PowerShell parser accepted the launcher. An isolated backend using temporary data reached its ready state on 8767, but this shell could not complete a local HTTP request, so the API and dashboard were not independently verified. No production monitor was started or restarted. The desktop inventory showed no Folio window; the existing private database's modification time was changing while its writer was not identifiable, so it was left untouched. A private prelaunch SQLite backup passed `quick_check` and remains outside the shareable archive. C: had 1.099 GiB free after the source export, just above the user's 1 GiB reserve; D: was not mounted. Do not load a model or create a large build until disk headroom is restored. Tests and a production build were not run for this launcher/documentation-only change.

# November 22, 2026 — show article text availability in News

News Pulse now reports whether an item has publisher-provided feed text, a recently saved public-page capture, a blocked/unavailable page, an expired capture, or no access check. **More filters → Article text** lets you find stories by those states. Company-feed text and market-feed text both open in the existing expandable reader; its labels distinguish publisher feed excerpts from publicly readable page captures and link back to the original source.

Page reads remain on demand and use the existing public-access, robots, throttling, and cache rules. Folio does not bypass paywalls; gated stories continue through the publisher's own page when the user has access. Build passed and all 96 existing frontend tests passed; Python syntax compilation passed. The two focused Python test files could not run because `pytest` is not installed in either Python environment. Both D:-independent Mac source archives were refreshed with the production build and current source (263 files; dated ZIP 1,169,381 bytes, SHA-256 `b1e17a490d2a2cc547f3ca9fc3c1b107bf438f098af6ae38142687c76aa20d38`); CRC, executable launcher, and private-data/model exclusions were verified. The browser at `127.0.0.1:4173` still shows the older News filter list. The guarded frontend launcher got no Folio health response from this shell session, so it started no preview and changed no process or database; activation remains unconfirmed. No external code, new dependency, or new public data source was used in this change.

# November 22, 2026 — refresh saved public article text from News

Added **Refresh text from publisher** for saved public-page captures, including captures that Folio did not truncate itself. A successful read replaces the saved capture; blocked or unavailable refreshes leave the previous text visible. If an older running monitor ignores the new refresh request and returns the unchanged capture timestamp, the reader explains that the background service needs to be reopened. The existing reader still checks robots rules and public access, and it does not bypass subscriber gates.

The public CNBC page opened from Folio shows the full page body publicly, with an inline related-coverage module between article paragraphs. The checked-in extractor already has a regression test to remove this module and keep later paragraphs; a previous extraction was saved before that fix. The current local SQLite table has no `extractor_version` column, so the cache migration has not run against this copy of the data yet.

Verification passed: 47 reader/article integration tests, TypeScript project build, and Vite production build (1,705 modules). The first `pnpm run build` attempt hit a Windows workspace-path `EPERM`; the already-installed TypeScript and Vite binaries completed the same build without installing packages. Refreshed the D:-independent Mac source archive with the backend, frontend, docs, and current 33 built assets: 263 entries, 1,165,277 bytes, SHA-256 `d6fe63e240460808fa63966ab3e412a78fd6ebf6c0c56f7fc07c139253f7b960`. ZIP CRC, updated source comparisons, private-data/model exclusions, and executable Mac launcher checks passed.

The in-app browser returned HTTP 200 from the running monitor's health endpoint and showed News with the article reader. The guarded Windows launcher still cannot identify the process from this command session and will not start a duplicate. No process was stopped and the service was not restarted, so the backend cache migration and refresh control are **not yet confirmed active in the running service**. Publicly gated or blocked articles remain available only through the publisher's own page when the user has access. D: was not visible; the existing local model service reported that its already-loaded model still responds, while its weight file is unavailable on D:. Preserve the user's 1 GiB free-space floors.

## November 22, 2026 — article-reader service version check

The local health response now includes the loaded publisher-reader version. The Windows launcher compares it to the installed reader version and writes `data/backend-update-required.txt` with a clear explanation when the service is older. It keeps the existing process and data safe; it does not try to restart a listener whose owner cannot be verified. The News reader already reports an unchanged saved timestamp if an older service ignores the refresh request.

Verification passed: 51 focused publisher-reader, article-integration, News-reading, and health-payload tests; Python compilation; TypeScript project build; Vite production build (1,705 modules); and PowerShell parser validation. The default `pnpm build` wrapper hit a workspace-path `EPERM`; the installed local TypeScript and Vite binaries completed the same build without package installation. The running Windows service was not restarted, so activation remains unverified. Article text is complete only when a publisher exposes it; paywalls, robots rules, and access blocks remain in force.

The News reader now names the desktop action **Open publisher page in Folio** and labels the original-source link as opening in the browser. That lets you use a publisher account you already have in your browser while keeping Folio's own extraction limited to publicly readable text.

Refreshed the D:-independent Mac source archive: 263 entries / 1,167,372 bytes, SHA-256 `6221fc6269ec62d4634c348da6175ba9fdd6656c4a09954159b6a95ca2988125`. ZIP CRC, current server/reader/docs/build contents, private database/model exclusions, and executable Mac launcher mode were verified. It remains a runnable source package, not a native Mac installer. The frontend wording update passed TypeScript and Vite production builds.

# November 22, 2026 — refresh stale publisher extractions after reader upgrades

Added an article-extractor version to the saved public-page cache. Older cached article bodies are not deleted by this migration, but Folio no longer serves them as current, marks them as saved-page text, includes them in News text search, or reuses them in local semantic search. They remain stored until a successful refresh or normal bounded-cache eviction. The next user-requested read refetches the same saved public URL and replaces the older cache only after a successful read. Existing publisher access rules and request limits remain in place. Updated the README and Mac quick start.

Verification passed in Folio's `.venv`: 15 article-integration tests, 7 News-reading tests, and 23 publisher-reader tests. These cover old-schema migration, retaining old text, refresh-on-read, and hiding stale text from News filters. The first attempt with system Python lacked Trafilatura; the project's configured environment passed all reader tests. No frontend code changed.

Runtime activation remains unresolved. Read-only health probes to API port 8766 and preview port 4173 failed from this command session. The Windows process windows are at a higher integrity level than the Computer Use helper, so their process-owner details cannot be read. No process was stopped, no port guard was bypassed, and no service restart was attempted. The cache-version migration will apply when the existing Folio service is safely restarted.

Refreshed the D:-independent Mac source archive: 263 entries, 1,166,457 bytes, SHA-256 `8e6824edef023a84304ebf5f4f5ca5d0f3c550d9c9d8dab4c0d361c3fc792e85`. ZIP CRC, five changed-source comparisons, private-data/model exclusions, and the Mac launcher's executable permission passed.

# November 8, 2026, 10:26 PM ET — analysis restatement guard added; safe runtime adoption pending

Folio's live API remains healthy (`127.0.0.1:8766`, HTTP 200). The D: Llama, LM Studio embeddings, Qdrant, and SearXNG endpoints are responding; semantic status is `ready` at 23/160, and the prior saved-news query returned six candidates. SearXNG discovery reports 96 saved leads, 89 query targets, a 15-minute interval, zero failures, and eight results in its most recent scheduled run.

The live database integrity check is `ok`. At 10:26 PM ET, sources were 270 `ok`, 13 `error`, 4 `partial`, 16 `paused`, 18 `resolved`, and 3 `setup`; research jobs were 386 `ready`, 23 `error`, 0 queued, and 0 running; instruments were 81 `watching`, 2 `sold`, and 3 `unverified`. Comparing the original Form 4 baseline shows 21/34 recovered to `ok`, 13 still `error`, and four false Form 4 rows `resolved`. C: had 5.38 GiB free, D: 2.14 GiB, and available RAM 8.11 GiB; all user-set floors are met.

Updated local analysis instructions to require reasoning that adds a distinct implication, not a paraphrase of a cited source sentence; uncertainties now need a specific caveat or open question. The validator drops reasoning that overlaps a cited source sentence by at least 80% and rejects plain factual restatements in the uncertainty field. The omission notice now explains that repeated facts may be removed. The focused `test_research.py` suite passes 117 tests. A replay of the actual D: Llama output through the updated partial validator retained three exact quotes, removed two source-restatement reasoning lines and a plain fiscal-calendar fact, retained a specific tariff uncertainty, and added the omission notice.

The Python service was not restarted: Windows denied both the WMI process-owner query and the read-only TCP owner-table query, so I did not stop a listener whose identity could not be confirmed. The live API and source monitor remain healthy, but the new backend validator is **not yet verified as loaded by the running service**. Browser policy still prevents visual inspection of the extension-wrapped tab. This turn used the existing local D: services only; no public endpoint, third-party code, or package was used or added. See [the current continuation goal](docs/FOLIO-CONTINUATION-GOAL.md) and [local-backend notes](docs/SESSION-NOTE-2026-11-08-local-backends.md).

# November 8, 2026, 10:06 PM ET — D: semantic search and background discovery verified

Folio is healthy at `127.0.0.1:8766` (HTTP 200, version `0.3.0`). Existing D: Llama `llama3.2:3b`, LM Studio `text-embedding-nomic-embed-text-v1.5`, Qdrant `folio_news_v1`, and SearXNG responded. Folio reports semantic status `ready`, 23 of 160 items indexed, and a local saved-news lookup returned six related candidates through LM Studio and Qdrant. Qdrant's separate `indexed_vectors_count` reports 0, but the live query succeeded. SearXNG background discovery is `ok`: its 89-query rotation refreshed 8 candidate links in the latest scheduled check, with 88 leads saved and a 15-minute interval. The latest SearXNG run did not fetch article pages or queue AI reviews; leads remain unconfirmed search results. C: had 5.38 GiB free, D: 2.14 GiB, and available RAM was 7.41 GiB. Both disks remain above the user's 1 GiB floors and RAM remains above the separate 5 GiB model-load gate.

The live database passes SQLite integrity check. At 10:05 PM ET, sources were 266 `ok`, 17 `error`, 4 `partial`, 16 `paused`, 18 `resolved`, and 3 `setup`; research jobs were 386 `ready` and 23 `error`; instruments were 81 `watching`, 2 `sold`, and 3 `unverified`. Against the saved pre-reconciliation source baseline, 17 of the 34 original Form 4 failures are now `ok`, 17 remain `error`, and the four false Form 4 rows remain `resolved`.

Retried exactly one LITE 10-Q analysis from the official SEC EDGAR document using the already-running D: Llama. Folio saved three short source quotes/facts and three uncertainty notes, with a partial narrative-excerpt scope. Its two reasoning entries mostly restate the facts, and at least one uncertainty is generic; treat this as a low-insight filing summary, not an investment conclusion. A private SQLite online backup made before the retry is `data/folio-before-litenq-retry-20261108-215713.sqlite3` (33,443,840 bytes, integrity `ok`).

The News coverage UI fix remains built and its focused source-status test (5/5) and TypeScript/Vite build passed earlier this session. The browser safety policy still prevents visual inspection of the extension-wrapped Folio tab. This follow-up used the public [SEC EDGAR filing](https://www.sec.gov/Archives/edgar/data/1633978/000162828026069615/lite-20260926.htm) through Folio's existing bounded fetcher; no public code or package was copied or installed. Keep using the existing D: systems first.

# November 8, 2026, 9:49 PM ET — News coverage states clarified; SEC retry advancing

At 9:46 PM ET, Folio health returned HTTP 200 (`0.3.0`), and the existing D: Llama `llama3.2:3b`, LM Studio embeddings, Qdrant `folio_news_v1`, and SearXNG endpoints responded. C: had 5.43 GiB free and D: 2.14 GiB, both above the 1 GiB floors; retain the 5 GiB available-RAM model-load gate.

At 9:48–9:49 PM ET, SQLite integrity was `ok`; sources were 263 `ok`, 20 `error`, 4 `partial`, 16 `paused`, 18 `resolved`, and 3 `setup`; research was 385 `ready` and 24 `error`; instruments were 81 `watching`, 2 `sold`, and 3 `unverified`. Compared with the saved pre-reconciliation baseline, 14 of the 34 original Form 4 errors are now `ok`; 20 remain. The live monitor completed another bounded retry at 9:48 PM, so it is advancing one older record per SEC cycle. The earlier manual retry preflight noticed the selected row had already changed and aborted before making a request.

The News coverage panel now counts paused sources separately from failures and partial coverage separately from recent successes. Partial SEC/feed checks become stale after their existing freshness window; labels and colors show partial or paused coverage without marking it as a successful complete check. Focused source-status tests passed (5/5), and `npm run build` passed; Vite reports the existing large JavaScript chunk warning.

The browser policy still prevents visual inspection of the extension-wrapped tab. The API, shared database, and current D: services were verified; no external package or third-party code was copied or installed. Folio continues using its existing official SEC EDGAR polling and local D: backends. See the current [continuation goal](docs/FOLIO-CONTINUATION-GOAL.md) and [runtime note](docs/SESSION-NOTE-2026-11-08-local-backends.md).

# November 8, 2026, 9:30 PM ET — D: services verified; recent analysis recovered

Folio is healthy at `http://127.0.0.1:8766/api/health` (HTTP 200, version `0.3.0`). Existing D: services are responding: Llama `llama3.2:3b` at `127.0.0.1:1235`, LM Studio `text-embedding-nomic-embed-text-v1.5` at `127.0.0.1:1234`, Qdrant `folio_news_v1` (green, 24 points) at `127.0.0.1:6333`, and SearXNG at `127.0.0.1:8080`. The configured Llama model directory is present on D:. C: has 5.45 GiB free; D: has 2.14 GiB free, above the user's 1 GiB floors. Keep the separate 5 GiB available-RAM model-load gate.

Latest live SQLite integrity check is `ok`. Sources: 259 `ok`, 24 `error`, 4 `partial`, 16 `paused`, 18 `resolved`, 3 `setup`. Research: 385 `ready`, 24 `error`; instruments: 81 `watching`, 2 `sold`, 3 `unverified`. A private online backup made before the Bloom calendar status update is `data/folio-before-bloom-calendar-reconcile-20261108-212148.sqlite3` (33,386,496 bytes, integrity `ok`).

Using the existing D: Llama and updated code, five recent AI jobs recovered: one complete briefing and four clearly labeled partial reviews with validated citations. Two recent evidence/safety failures remain withheld; three SEC-fetch jobs were left untouched. Of 34 prior valid Form 4 source errors, nine have since recovered through normal polling; 25 remain, plus one newer error. An official SEC XML diagnostic parsed eight transaction rows, but that one-off request did not change its saved Folio record. Bloom Energy's official calendar endpoint returned a valid 329-byte feed with no event items; Folio now marks the source `partial` and preserves saved future dates instead of treating an empty feed as proof that no event exists.

Focused research, tracking, and provider checks passed (nine targeted invocations, with one overlap). The browser policy denied inspection of the existing extension-wrapped Folio tab, so no visual review was completed. The listener was not restarted; its process owner could not be verified safely, so the source changes may not be loaded in the running server. Folio's API and shared database are healthy. No third-party code or package was copied or installed. This follow-up used the public [SEC EDGAR filing endpoint](https://www.sec.gov/Archives/edgar/data/1321655/000182395226000024/wk-form4_1792454773.xml) and [Bloom Energy event feed](https://investor.bloomenergy.com/rss/event.aspx); the configured private SEC contact was not exposed. Continue using the systems already on D: first.

# November 8, 2026, 8:42 PM ET — false Form 4 errors reconciled; D: systems live

Folio is healthy at `http://127.0.0.1:8766/api/health` (HTTP 200, version `0.3.0`). The existing D: systems respond: Llama `llama3.2:3b`, LM Studio Nomic embeddings, Qdrant `folio_news_v1` (green, 24 points), and SearXNG. Folio's configured Llama GGUF is present on D:. C: has 5.56 GiB free and D: 2.14 GiB free, above the user's 1 GiB floors; the separate 5 GiB available-RAM load gate remains.

Created a private SQLite online backup at `data/folio-before-form4-reconcile-20261108.sqlite3` (33,316,864 bytes; integrity check `ok`). The startup migration in `backend/store.py` resolved four legacy Form 4 enrichment errors linked to non-Form-4 filings. All four original filing events and attempt timestamps remain intact. The live DB now has 250 `ok`, 34 `error`, 16 `paused`, 3 `partial`, 18 `resolved`, and 3 `setup` source rows; research jobs are 380 `ready` and 29 `error`; 81 verified instruments are watching, 2 are sold history, and 3 are unverified. One genuine Form 4 row changed from `error` to `ok` during the same interval as Folio continued polling; 34 genuine Form 4 errors remain for diagnosis. Database integrity is `ok`.

The focused migration test `test_old_non_form4_false_errors_are_resolved_on_open` passed. The live DB migration is applied and visible to Folio; the new startup migration code has not been loaded into the running process because Windows denied access to the process-command-line query needed to verify ownership before a restart. API and database state were checked, but no visual browser check was completed. No new package or external code was used. RSSHub/Scrapy and semi-live prices remain outstanding.

# November 8, 2026, 7:59 PM ET — D: systems live; disabled source statuses reconciled

Folio's health endpoint returns HTTP 200 (`0.3.0`, network polling enabled). The existing D: services are reachable: Llama `llama3.2:3b`, LM Studio `text-embedding-nomic-embed-text-v1.5`, Qdrant collection `folio_news_v1` (green, 24 points), and SearXNG's existing HTML path. C: has 5.68 GiB free and D: 2.14 GiB free, both above the user's 1 GiB floor. The separate 5 GiB available-RAM loading gate remains. A public `NVDA` query was used to confirm the local SearXNG HTML path; its selected `google cse` engine can receive public search terms, and no holdings, credentials, or private notes were sent.

Backed up the live database with SQLite's online backup API to `data/folio-before-disabled-feed-reconcile-20261108.sqlite3` (33,255,424 bytes). Disabled feeds that had stale `error` or `ok` badges now show `paused`, including U.S. DOL, UN Geneva, UN News, and USTR; prior source messages and check timestamps are preserved. All 10 disabled feeds are paused. The source counts are 241 `ok`, 47 `error`, 16 `paused`, 3 `partial`, 14 `resolved`, and 3 `setup`; research jobs are 380 `ready` and 29 `error`; 81 verified instruments are active, 2 sold-history records remain, and 3 instruments are unverified. The focused reconciliation test passed (1 test). The broader monitor-suite run did not produce a retrievable final report, so it is not claimed as passing.

`backend/providers.py` now reconciles disabled feeds each monitor tick. Folio remains healthy and the live database was updated, but this service process was not restarted because the sandbox could not verify ownership of the listening process. The new code will load on a safe service restart. The open archived Brave tab could not be observed under browser safety policy, so the refreshed screen was not visually confirmed. RSSHub and Scrapy remain uninstalled; price data remains disconnected pending the separate adapter.

# November 8, 2026, 7:31 PM ET — D: systems live in Folio

Folio is healthy on `127.0.0.1:8766`, and the refreshed Analysis screen shows Local AI ready. The user-authorized 1 GiB free-space floor is respected: C: 5.42 GiB free, D: 2.14 GiB free; local model loading still requires 5 GiB available RAM. Folio now uses the existing D: Llama 3.2 3B, LM Studio Nomic embeddings, Qdrant 1.19.0 and SearXNG. The local semantic index reports 24 of 160 recent items. Background SearXNG discovery returned eight candidate leads; its selected `google cse` engine may receive public ticker/company/theme terms only. Leads are not saved news, AI reviews, or alerts. The live restart was preceded by a private SQLite backup. See [the updated local-backend note](docs/SESSION-NOTE-2026-11-08-local-backends.md).

# November 8, 2026 — earlier local D: backend setup snapshot (superseded)

See [the current local-backend note](docs/SESSION-NOTE-2026-11-08-local-backends.md). The user lowered both C: and D: minimum-free-space floors to 1 GiB; at 5:34 PM ET, C: measured 5.14 GiB free and D: 2.14 GiB. The launcher, runtime validation, model setup helper, and user guide now use the 1 GiB floor; the separate 5 GiB physical-RAM guard remains. Source code and production UI now reuse D: LM Studio embeddings and Qdrant for bounded semantic related-news candidates and add SQLite indexes. The Qdrant collection exists but is empty until Folio restarts onto the new backend; the built UI hides its related-coverage control until that backend reports support. Python compilation, temporary-database initialization, and the direct TypeScript/Vite production build passed. Runtime verification remains pending because Windows denied lookup of the running port owner; the AI queue snapshot had 13 queued, 0 running, 366 ready, and 28 error. Older reserve and scraper entries below are historical; follow the current note.

# November 8, 2026, 4:50 PM ET — earlier runtime and news-discovery recheck (historical)

Checked around 4:50 PM ET from the Folio project on Windows.

- `http://127.0.0.1:8766/api/health` returned version `0.3.0` with network polling enabled; the homepage returned HTTP 200 and served the production dashboard. The local AI endpoint returned the configured `llama3.2:3b` model. This verifies endpoint responses during this check, not a visual browser review or guaranteed persistence after this session.
- The live database showed 81 active verified instruments, 2 sold-history records, 3 unverified records, 22 enabled of 23 alert rules, and 11 enabled of 16 issuer feeds. Source counts were 219 `ok`, 3 `partial`, 77 `error`, 7 `paused`, 3 `setup`, and 14 `resolved`. The AI queue was 19 queued, 359 ready, 1 running, and 28 error. These counts are dynamic.
- SEC EDGAR showed 65 successful issuer checks. Form 4 enrichment had 42 `ok`, 14 `resolved`, and 68 still carrying the old generic error. The code has a bounded legacy retry path, but those 68 records did not change during the observed SEC cycles; adoption and retry behavior still need investigation before claiming cleanup is live.
- SearXNG is already reachable at `127.0.0.1:8080` and its homepage is titled `SearXNG`. A single generic diagnostic query (no tracked company names) to `/search?...&format=json` returned HTTP 403. The official API docs state JSON must be enabled by the instance administrator. Do not switch to HTML scraping or bypass the configured format restriction. The instance version/config path is not yet identified.
- No listener was found on RSSHub's usual local port 3000. Scrapy is **not** importable in Folio's `.venv`; an earlier PowerShell check produced a false positive by treating the string `False` as true. Docker's engine API and WSL access remain denied. No packages were installed and no external source code was copied.
- C: had about 4.91 GiB free, below the 5 GiB reserve; D: had 2.14 GiB free. Folio's entire `data` folder was about 0.47 GiB. `pagefile.sys` was 14.71 GiB and had a modification time near the observed free-space drop; this is a possible contributor, not a proven cause. Do not install or download scraper dependencies until C: is back above reserve. No user files or caches were deleted.
- The existing saved Google News RSS search feed embeds the tracked company names/tickers in its query. The existing monitor polled configured SEC, issuer, macro, publisher, and Google News RSS sources; no tracked-company query was sent to SearXNG. The saved feed does not include share quantities or cost basis, but the query does disclose the watchlist terms to Google News.
- A durable workflow preference was saved at `C:\Users\Wright Kigame\Documents\Codex\AGENTS.md`: prefer proven open-source core logic and prebuilt libraries where appropriate, inspect tests before implementation, use suitable scripts/tools, review external scripts before execution, and disclose external code/packages/endpoints with license/version details.

Official references consulted this session: [SearXNG Search API](https://docs.searxng.org/dev/search_api.html), [SearXNG repository and AGPL license](https://github.com/searxng/searxng), [Scrapy 2.20 Windows installation guidance](https://docs.scrapy.org/en/latest/intro/install.html), [Scrapy BSD-3-Clause license](https://github.com/scrapy/scrapy/blob/master/LICENSE), and [Scrapy AutoThrottle guidance](https://docs.scrapy.org/en/latest/topics/autothrottle.html). No package or code was installed or copied.

## Next action

This 4:50 PM snapshot's next action is superseded by the 7:31 PM live check above: the user's current C:/D: reserve is 1 GiB, the local SearXNG HTML path is working, and background discovery is active. Continue source-health and Form 4 diagnosis, evaluate RSSHub/Scrapy as later coverage layers, and integrate the separate semi-live price system after the user provides it.

# November 8 — per-company source freshness in News

- NewsPulse now joins each active tracked ticker to its per-issuer SEC check and enabled issuer feeds. The coverage list keeps saved-story activity separate from connector health and shows each ticker's source state, latest attempt, and last success. A missing saved story is not presented as “no news.”
- Per-issuer SEC, company-feed, and research-feed checks use a two-hour freshness window, consistent with Folio's five-minute polling cycle. The News source panel uses the same helper and distinguishes retrying errors from stale or unavailable sources.
- TypeScript and Vite production builds passed with the already-installed local binaries; all 86 frontend tests passed. The existing large JavaScript chunk warning remains. `pnpm run build` could not resolve the workspace path (`EPERM`); no dependencies were installed.
- Latest database snapshot around 4:28 PM ET: 218 `ok`, 3 `partial`, 78 `error`, 7 `paused`, 3 `setup`, 14 `resolved`; 68 generic Form 4 messages; AI queue 31 queued, 348 ready, 1 running, 27 error. Counts are dynamic. C: had 6.26 GiB free and D: 2.14 GiB free.
- Ports 8765, 8766, and 1235 had no listener on the last check. The health endpoint returned version 0.3.0 once after invoking the launcher, but persistent runtime and the Analysis browser window remain unverified. No external source, codebase, endpoint, or package was used in this UI change.

# November 8 — bounded legacy Form 4 diagnosis

- The SEC collector now checks one older filing per cycle for the exact legacy generic XML error, after newer Form 4 candidates. It honors the existing one-hour retry cooldown. Once the old error is classified, it no longer matches the legacy query, so a clear denial is not retried by this cleanup path. Four generic source rows currently have no matching saved Form 4 event and are left untouched.
- Added a regression check for a three-day-old generic error: after cooldown, a mocked HTTP 403 is recorded specifically and is not fetched again on the next call. `py_compile` passed and all six focused Form 4 tests passed.
- The full 98-test monitor run had 15 Windows socket permission errors (10013) and six optional Web Push skips. Its live-price threshold test used future fixture timestamps; that fixture has since been corrected and the isolated test passes. The full monitor file has not been rerun after the correction.
- No public endpoint, third-party code, or package was used in this change.

# November 8 — Form 4 source diagnostics and active AI queue

- Form 4 enrichment failures now retain a safe, specific reason for future checks: HTTP 403/429/404 and other HTTP responses, network errors/timeouts, malformed or unsupported XML, missing XML listings, redirects, and response-size limits. The collector does not store fetched response text, expose raw exceptions, or bypass access denials. Existing saved generic errors remain unchanged until a later eligible Form 4 check uses the updated provider.
- `backend/providers.py` compiled, and all five focused Form 4 monitor checks passed, including the new 403 denial case. No frontend build was needed for this backend-only change.
- During local observation from about 3:27 to 3:46 PM ET, the database counts changed from 92 to 78 queued, 293 to 306 ready, one running, and 20 to 21 errors. `data/ai-error.log` showed active llama.cpp generation, and the configured D: model file exists at its expected size. This confirms queue activity, but the count changes do not prove every result completed successfully.
- C: had 6.28 GiB free and D: 2.14 GiB free. Docker is installed but its engine API and WSL access were denied; Scrapy is not installed. No scraper service, package, or third-party code was added. Preserve the 5 GiB C: and 2 GiB D: reserves while evaluating discovery options.
- Direct health checks on ports 8765, 8766, and 1235 were blocked by host socket permissions; this turn could not verify the monitor or model through their HTTP health endpoints or visually inspect the browser.
- Public source consulted: the [SEC EDGAR Palantir Form 4 page](https://www.sec.gov/Archives/edgar/data/1321655/000182392326000015/xslF345X06/wk-form4_1793404885.xml). It confirmed the stored SEC display URL is a Form 4; the browser fetcher could not parse the raw `text/xml` response, so the historical parser failures' root cause remains unknown. No external code or package was copied.
- Scraper feasibility review used the [official SearXNG container guide](https://docs.searxng.org/admin/installation-docker) and [license](https://github.com/searxng/searxng/blob/master/LICENSE), the [RSSHub license](https://github.com/DIYgod/RSSHub/blob/master/LICENSE), and [Scrapy 2.20 installation documentation](https://docs.scrapy.org/en/latest/intro/install.html) plus its [BSD-3-Clause license](https://github.com/scrapy/scrapy/blob/master/LICENSE). SearXNG's normal deployment needs Docker/Podman or Linux, unavailable here; RSSHub documentation returned 403 to this research tool, so Windows deployment remains unverified; Scrapy supports Python 3.11+ and x64 Windows wheels and is the clearest native candidate. The unofficial [Windows SearXNG wrapper](https://github.com/Kerberos255/searxng-windows) claims native support, but its license could not be verified and its README says search queries go to configured upstream engines; it was not installed or copied. No packages or services were added.

# November 8 — related coverage threads and refreshed database state

- The current private database was updated around 3:20 PM ET. It contains 86 instrument records: 81 active verified, two sold-history, ABB awaiting verification, and unresolved Solaris Energy and Atepilat. There are 23 saved alert rules (22 enabled), 11 enabled issuer feeds, 323 source records, and no quote, daily-bar, or intraday-bar records.
- Stored source states are 219 `ok`, 3 `partial`, 77 `error`, 7 `paused`, 3 `setup`, and 14 `resolved`. The most recent saved errors are 403 denials for BLS, Reddit, Amazon, Meta, and Broadcom calendars. Older SEC Form 4 XML parsing errors remain. Do not bypass denials; review timestamps and improve only a confirmed parser or endpoint defect.
- Research jobs in SQLite: 281 ready, 99 queued, 1 running, and 20 error. The configured `llama3.2:3b` was ready in the prior API snapshot. The current localhost request was blocked by host socket permissions, so this turn did not verify present server health. C: has about 11.77 GiB free and D: about 2.14 GiB free.
- NewsPulse now adds a collapsed “Possible related coverage” thread to a story when another saved record has the same tracked ticker, publication time within 72 hours, and a high-overlap headline. Each original source and publication time stays separate. The section warns that matching does not establish a duplicate, update, or independent corroboration. The TypeScript/Vite production build passed; no test suite or live-browser visual check was run.
- This turn used only the project files and local database. No public endpoint, third-party code, or new dependency was used.
# November 8 — News and Analysis continuation

- Latest verified local health snapshot (about 3:03 PM ET): monitor `0.3.0` answers on `127.0.0.1:8766`; port 8765 refuses. Folio has 81 verified active instruments, two sold records (`INTW`, `FBL`), ABB awaiting verification, and two unresolved names (Solaris Energy and Atepilat). There are 23 saved alert rules and 11 enabled issuer feeds.
- Stored source statuses at that snapshot: 219 `ok`, 3 `partial`, 77 `error`, 7 `paused`, 3 `setup`, 14 `resolved`. Treat these as last-known results; inspect attempt/success timestamps before calling a source fresh. Local AI `llama3.2:3b` is ready from D:, with 122 queued, 1 running, and 19 error reviews. No price keys or saved bars are present.
- Folio's saved D: free-space reserve remains close: C: had about 11.85 GiB free and D: about 2.14 GiB free. Keep the model on D: and cap any new scraper runtime, cache, and page storage.
- NewsPulse now shows per-company saved-story activity for the selected 24-hour, 7-day, or 30-day window. It distinguishes zero matching saved items from an assertion that a company has no news. It also has a browser-local reading list capped at 100 stories. The production TypeScript/Vite build passed; the live browser view was not visually verified in this pass.
- Updated [docs/FOLIO-CONTINUATION-GOAL.md](docs/FOLIO-CONTINUATION-GOAL.md) as a reusable next-chat goal. It prioritizes source reliability, News/Analysis, recovery of local AI reviews, then a staged news-discovery evaluation with SearXNG (metasearch), RSSHub (feed generation), and Scrapy (scoped crawling). The user authorized public information, endpoints, open-source code, and examples to inform or supply future work, and asked to be told whenever these are used. This pass reviewed official project documentation; no third-party code or dependency was copied or installed.
# November 8 — paused-feed recovery

- Settings now labels company feeds that Folio paused after an access denial and shows the saved source message. A one-click **Try again** re-enables the feed and requests an immediate source refresh; if the source still rejects access, the existing collector pauses it again. This uses the existing feed and refresh endpoints.
- The production TypeScript build and Vite bundle completed successfully. The existing large JavaScript chunk warning remains. No automated test suite was run.

# November 8 — RDDT calendar coverage

- Added Reddit's official [Investor Events page](https://investor.redditinc.com/news-events/investor-events/default.aspx) as a tracked RDDT calendar source. The parser requires the Upcoming Events section, validates Reddit event-detail links, and accepts only a full dated entry with a recognized event date. Reddit's official page currently says there are no events available, so no date was added.
- Registered `calendar:rddt` as `setup` pending the first monitor check. Backed up the private database first to `work/private-backups/Folio-before-reddit-calendar-2026-11-08.sqlite3`. Backend syntax compilation passed; no test suite was run.

# November 8 — Amazon calendar integration

- Added a connector for Amazon's official [Upcoming Events page](https://ir.aboutamazon.com/events/default.aspx). It follows event-detail links only inside that section and accepts only Amazon-hosted Add to Calendar records with an explicit iCalendar date. It also treats a verified empty Upcoming Events section as a healthy zero-event result; it does not invent future dates.
- Amazon company events are stored under the tracked AMZU instrument as underlying-company context. The event label identifies Amazon, and its summary says the event is not specific to the leveraged fund. No AMZN holding or instrument was added.
- The private database was backed up before adding `calendar:amzn`. That source is currently `setup`; the running monitor must load the updated collector before the first live check can mark it healthy. I attempted a background launch, but Windows returned “address already in use” for port 8766 and the current environment could not inspect the owning process or contact the local app, so I did not claim a first poll. `backend/providers.py` compiled successfully. No test suite was run.
- The follow-up device check found C: with 10.0 GB free, but Windows still could not see D: or the configured Llama model file. The saved model path and weights were left untouched; automatic local analysis remains dependent on reconnecting D:.

# November 7 evening — final usability check

- Added the official Meta Investor Relations Events RSS feed as an enabled source. Its first poll saved a baseline at 04:35 UTC, a later check hit a DNS failure, and the feed recovered with a successful check at 04:50 UTC. All 10 enabled issuer feeds and all 65 SEC issuer sources currently report success; six previously paused feeds remain paused.
- Added a dedicated Meta Upcoming Events calendar parser. It imports only official event-detail links with a full date, preserves date-only entries when the issuer gives no recognized time zone, and accepts Meta’s explicit empty-upcoming-events message. The [official page](https://investor.atmeta.com/investor-events/default.aspx?ShowEvents=FUTURE) currently lists no upcoming events. Its calendar source is marked `setup` until the monitor reloads and performs the first check; the nine previously configured calendar sources still show their last DNS errors. Backend syntax compilation passed.
- The existing desktop shortcut is present and the Windows launcher opens Folio Analysis at `http://127.0.0.1:8766/?view=analysis`; a fresh browser profile starts on News Pulse. The database still contains 81 verified active instruments and 22 enabled alert rules. D: was not visible to Windows during this check, so the 126 queued AI reviews wait for the configured model; 251 reviews are ready and 19 are in error. No price bars have arrived, and Alpaca remains unconfigured as previously deferred.
- The app and saved research data remain usable while AI and price coverage are unavailable. No model files or credentials were moved or changed.

# November 7 continuation — analysis desk and Windows startup

- Added Bollinger %B/width and Wilder ADX/+DI/−DI to the technical readings, mover context, and AI evidence. Added enabled close-above/close-below Bollinger alert rules and included them in technical alert explanations. Production build completed successfully; Python files compiled.
- Windows could not bind the prior local port 8765. Folio now defaults to 8766 across its Windows launcher, service, frontend connection, desktop CSP, Vite proxy, and current setup guide. The local server is running at `http://127.0.0.1:8766` using `data/`.
- Made the AI queue put fresh source reviews ahead of older queued work while retaining explicit request priority and keeping older jobs queued. This targets the user’s 126-item backlog after the model returns.
- Configured the official Axon Investor Relations press-release RSS feed. The first poll has not succeeded: at 03:55 UTC the active issuer feeds all reported DNS lookup failures. Folio will retry; do not count Axon as verified coverage until a poll succeeds.
- Current local state: 81 verified active instruments, zero saved price bars, 126 queued AI reviews, and no `llama-server` process. D: and the configured model are still absent. C: has about 10.9 GB free. Price data still needs the user’s Alpaca credentials; account setup remains deferred.

# Live single-story priority — October 28

- The single-story Analyze source control now uses the already-running batch news endpoint for articles with excerpts, reusing and prioritizing a queued dedicated review without interrupting current analysis. Stories without excerpts and filings keep their existing paths; the later backend change remains pending restart for those paths.
- The production build passed. In the live News view, requesting an already queued Data Center Dynamics story left one matching job and added one priority entry, confirming reuse and promotion without restarting the service. Result completion was not observed during this check.
# Single-story analysis request — October 28

- Changed explicit Analyze source requests to reuse an existing dedicated story review and prioritize it if it is still queued, rather than creating a duplicate behind background work. Explicit original-filing requests are also prioritized if queued. Completed and failed results are not silently rerun.
- Two focused priority checks and 83 research checks passed. The live service was not restarted because a GEV earnings-facts analysis was running; the new code takes effect at its next restart and remains unverified in the running app.
# Infrastructure and utility news feeds — October 28

- Connected public feeds from Data Center Dynamics, Data Center Knowledge and Utility Dive as publisher-news topic sources. Real collector polls succeeded and stored 20, 48 and 10 source-attributed items respectively. Publisher items do not create company-release alerts; explicit company mentions use the existing conservative matcher.
- The private database was backed up first. New substantive recent excerpts are eligible for automatic local AI, but completed AI summaries and later scheduled polls for these new sources were not observed during setup. These feeds may be incomplete or contain sponsored content; their published excerpts remain linked to the sources.
# Semiconductor source in Analysis — October 28

- Confirmed that four Semiconductor Engineering items were automatically queued for local AI. In the live Analysis → Market themes view, searching the source showed ten linked stories, including queued and eligible reviews across semiconductor and infrastructure topics. Some individual items can appear in more than one theme. Completion of an AI result for this source has not yet been observed.
- Verified the Analysis technical table now shows 81 active verified instruments. Price-based readings remain unavailable without a provider connection.
# Semiconductor Engineering topic feed — October 28

- Connected Semiconductor Engineering's public RSS as a publisher-news topic source after a successful Folio fetch and parser check. The first collector poll succeeded and saved ten source-linked items with excerpts; matching active tickers are attributed using existing conservative publisher matching and do not generate company-release alerts.
- The live source health reports success. The source supplies excerpts, not guaranteed complete coverage, and may include sponsored material. Recent substantive items are eligible for the existing local AI scheduler; a new analysis job from this feed was not yet observed while the worker was busy. The private database was backed up before connecting it. The Department of Energy candidate returned unsupported feed declarations and was not added.
# Analysis universe and issuer feed checks — October 28

- The Analysis technical table now lists only verified active tracked instruments; unresolved names and sold history remain preserved elsewhere. Search and group filters continue to work. The production build passed.
- Arista's officially listed press-release and event feeds returned HTTP 403 to Folio's collector. Candidate Coherent and Celestica feed endpoints also returned 403; none was connected or presented as active. Existing issuer and publisher sources remain available.
- The research_priority table now exists in the live database, indicating the pending priority schema was initialized by a later service restart. A live explicit-priority ordering check has not been performed.
# Analysis tab — October 28

- Added a dedicated Analysis navigation tab combining the tracked-universe market pulse, a source-linked desk for daily move and technical-signal analysis, market themes, company news, upcoming event briefs, coverage gaps, and a searchable/group-filtered company technical table. News and Technicals remain available independently. Analysis uses the existing source and AI pipelines and does not create a new data provider.
- Production build and 13 focused breadth, move-analysis and news-quality checks passed. The running app showed the new tab, local AI ready, market themes with current saved stories, and the technical table. Price history is still disconnected, so price-based calculations and causal analysis cannot be verified with live data. The explicit news-request priority change from October 26 was not verified active in this session.
# Explicit news request priority — October 26

- Implemented a durable priority queue for explicitly requested company-story analysis. A queued requested story is selected before background work, without interrupting the currently running item; completed or failed jobs are not silently rerun. Automatic scroll-discovery remains normal priority to avoid starving scheduled work.
- One focused queue test and all 83 research tests passed. The live monitor was not restarted because local AI was actively processing saved work; this code will take effect at the next service restart and has not yet been live-verified. Alpaca account setup remains deferred by the user.
# Live AI news verification — October 26

- With D: connected, Folio completed a fresh NVIDIA issuer-news analysis using llama3.2:3b. The saved result contains three source-linked quotations, two labeled reasoning items, and an excerpt-only scope note. Citation checks do not prove the reasoning is correct.
- The live News screen reported Local AI ready, showed recent SEC and issuer jobs in the queue, displayed a saved source-linked review, and labeled headline-only publisher items as skipped for automatic review. This check did not independently prove a newly visible story was queued solely by scrolling. Alpaca setup remains deferred at the user's request.
# External model reconnected — October 26

- The user reconnected D:. Windows recognized it, the configured llama-server started from the external model, Folio reported local AI ready, and one queued analysis completed successfully; a subsequent item was running. This verifies a real queue-to-result path, not the accuracy of all generated analysis. Folio still had 13 queued and eight error jobs at the check.
- The user does not currently have Alpaca keys and prefers account setup later. Stock price data remains disconnected.
# Recovery from interrupted AI connections — October 26

- On service restart Folio now requeues analyses that failed specifically with connection-reset, connection-aborted, or broken-pipe errors, alongside its existing timeout and URL-error recovery. It does not automatically retry source-validation failures. One previously interrupted job returned to the queue; 15 are queued and await the unavailable D: model.
- The targeted recovery case and 83 research checks passed. The private database was backed up before restart and service health passed. A real resumed inference remains unverified until D: is reconnected. An elevated Windows drive check showed only C:; no price-provider credentials were available.
# Free Massive history window — October 26

- Massive daily history requests now end on the previous New York date, matching the free Basic plan's availability and avoiding the current-day 403 documented by Massive. The idle history queue no longer invents a Massive success when Alpaca or no provider is in use.
- Two focused history-window checks and existing Massive and Alpaca daily-history checks passed. The database was backed up, Folio restarted, and service health passed. No actual provider account/key was available to validate a real response. D: remains unavailable.
- Provider reference: https://massive.com/knowledge-base/article/on-the-free-basic-plan-when-can-i-pull-the-previous-trading-days-data
# Calendar history retention — October 26

- Successful calendar refreshes now preserve past source-scheduled dates when those entries disappear from an upcoming-only source. Missing current/future source entries continue to be reconciled as before. The calendar explains that past schedules do not confirm an event occurred. Previously removed records were not restored.
- One refresh integration case, three existing calendar poller cases, and the frontend build passed. The database was backed up and the monitor restarted; health passed. D: and price-provider access remain unavailable.
# Same-day issuer calendars — October 26

- Bloom Energy, Broadcom, NVIDIA and Microsoft calendar parsers now retain the current day as well as future dates. This lets the monitor discover same-day issuer events and prevents its normal reconciliation from dropping a same-day entry solely because the date has arrived. Existing reminder rules still govern notices, and date-only events remain date-only.
- Two fixed-date same-day/yesterday checks and three existing calendar parser checks passed. The private database was backed up before a successful monitor restart. The Marvell feed also completed a later automatic check successfully. D: and market prices remain disconnected.
# Price feed coverage — October 26

- Alpaca source health now shows partial coverage when fewer than all active symbols return usable snapshots, and an empty response no longer advances the last-success timestamp. The message makes clear that quote timestamps govern freshness and that IEX is a single exchange. Partial source badges and dots display amber in Settings.
- Three coverage cases, an existing snapshot check, and the production frontend build passed. A private backup was saved before the monitor restart, and health passed. Real provider validation remains pending credentials; D: remains unavailable.
# Live price alert freshness — October 26

- Old IEX snapshots can still be saved as historical context, but quotes more than 15 minutes old no longer generate live daily-move or threshold alerts. A threshold crossing requires two observations no more than 15 minutes apart on the same New York market date, preventing an overnight comparison from claiming a live crossing. Existing alerts remain unchanged.
- Three targeted freshness cases and two existing live-alert checks passed. Folio was backed up, restarted, and its health endpoint passed. Actual price-feed behavior is unverified because provider credentials are absent; D: remains unavailable.
# Price setup status — October 26

- Overview and Alpaca Settings now distinguish saved credentials from a verified working connection. Saving keys says a source check is pending and points to Source health; the dashboard no longer marks saved keys green as proof that quotes or history were received.
- The production frontend build passed. No Alpaca credentials are configured, so a real credential save or successful quote could not be verified. D: remains unavailable. The user was asked to reconnect it and indicate whether Alpaca keys are available.
# Marvell release excerpts — October 26

- Folio now fetches one recent headline-only Marvell release per normal feed check from its verified investor-relations article host, extracts only official article paragraphs, and saves a bounded excerpt. This supplies text for eligible automatic news analysis without creating new alerts for old releases; failures use the existing retry backoff.
- A real source check saved 5,000 characters from the latest Marvell release and marked excerpt source health successful. Seven focused Marvell, AMD and Intel checks passed. A private backup was made before the service restarted and health passed. Subsequent automatic polling and an AI result for this article have not been observed.
- The other research API is not currently reachable; D: is unavailable and market-price data remains disconnected.
# Marvell investor news — October 26

- Added Marvell's official investor-relations release feed to the default company sources. The actual Folio collector fetched and saved ten releases on its first check, with a quiet baseline; source health reported success. Later releases are eligible for the normal company-news monitoring and alerts. A future scheduled poll has not yet been observed.
- Micron's official feed returned HTTP 403 and was not added. D: remains unavailable; automatic AI inference and market-price data remain disconnected.
- After updating the three feed-seeding test expectations for the added source, those three focused checks passed. The previous full tracking run had three failures from the old counts and one skip; it was not rerun in full. The live database was backed up before restarting Folio; service health passed.
# Report evidence filters — October 26

- Scheduled reports now retain news linked to multiple companies when at least one symbol is actively tracked. Unattributed broad stories remain eligible; stories attributed exclusively to untracked companies are excluded.
- Imported X evidence in digest and sentiment reports is limited to posts no more than 20 hours old at report time, matching the displayed coverage description. This does not connect a live X feed. Existing reports remain unchanged.
- Four report coverage checks and 83 research checks passed. The private database was backed up before restarting Folio, and its health endpoint responded successfully. D: and market prices remain disconnected.
# Report coverage and attribution — October 26

- Week-ahead reports now include upcoming tracked-company events, earnings, and macro calendar entries, including separate events that share one source page. Past timed events are excluded; date-only entries retain their date-only precision. Existing saved reports were not rewritten.
- Price evidence now identifies its saved provider and retains separate entries for each ticker. Market prices are still disconnected in this installation.
- Two focused report checks and 83 research checks passed. A private database backup was made before the service was restarted, and its health endpoint responded successfully. D: remains unavailable, so local model inference is still unverified.
# Browser notification setup timeout — October 26

- Permission requests and push-provider subscription requests now time out with an actionable message instead of leaving Settings stuck indefinitely. A later retry reuses a browser subscription if one exists; no server subscription is claimed until the full registration succeeds.
- Three focused notification tests and the production frontend build passed. In the live Brave browser, push setup remained at the notification-permission step; after 20 seconds the app displayed the retry instruction and re-enabled the button. No background subscription or delivery is confirmed. The setup tab was left available.
- D: remains unavailable and market prices remain disconnected.

# Push baseline and Windows startup — October 26

- A newly registered supported push device now starts with a quiet baseline of existing alerts, preventing a flood of old unread items. Future alerts remain eligible, existing subscriptions retain their delivery history, and saved alert/read states are untouched.
- The focused baseline regression and six push tests passed; the verified monitor was backed up and restarted successfully. The in-app browser's push provider is not accepted by Folio, so no server subscription was created there and background push delivery remains unverified. Desktop browser notifications still require its Folio window to remain open.
- Confirmed the enabled Windows sign-in task and desktop shortcut target this installation; the task's most recent run returned success. D: remains unavailable and prices remain unconnected.

# Desktop notification reliability — October 26

- A device without a saved notification cursor now establishes a quiet baseline instead of treating a missing cursor as zero and replaying old unread alerts. Equal quiet-hour start/end values now disable the quiet window consistently with the server. Failed synchronous notification delivery does not mark an alert as delivered or advance its cursor, allowing a later retry.
- Two desktop-notification tests and the production frontend build passed. In the live in-app browser, Settings showed desktop notifications enabled, and the permission check returned “System notifications enabled on this computer.” This confirms browser permission, not actual OS delivery; a test was not sent during configured quiet hours. The Folio window must remain open for this browser's desktop notifications.
- Web Push remains unsubscribed on this device and phone delivery is not verified. D: and market-price connectivity remain outstanding.

# Searchable market themes — October 26

- Market themes now supports literal search across linked company tickers, headlines, source text, and source names. Each topic can reveal 20 additional items at a time; a separate Other market coverage group retains stories that do not match a named topic. Labels explain that the view uses bounded recent saved items and a story can belong to multiple topics.
- Scroll-triggered AI discovery observes newly revealed and searched stories; removed cards cancel pending visibility timers. The model is still unavailable, so real inference for newly revealed stories remains unverified.
- Four focused market-story tests and the production build passed. In the live browser, searching for EIA Today in Energy found the saved October 22 refinery item, and the show-more control expanded an active theme.

# EIA energy analysis feed — October 26

- Connected the U.S. Energy Information Administration's public Today in Energy RSS feed as an additional macro/energy source, separate from its existing press-release feed. Its first poll succeeded and stored 19 linked items with source excerpts; its newest supplied item was dated October 22. Folio's normal topic-feed monitor will check it on subsequent cycles, and eligible recent substantive items may be queued for local analysis when the model is available.
- Tested the NRC news-release feed, but it returned HTTP 403 from Folio's connection and was not enabled. The EIA source was verified with Folio's actual parser and connection; the private database was backed up before adding it. A new EIA item has not yet been observed through a later scheduled poll.
- D: remains unavailable, so new local AI inference is not verified; prices remain unconnected.

# Financial period integrity — October 26

- Free cash flow now appears only when operating cash flow and capital expenditures have the same start date, end date, period type and USD unit. Different-duration inputs with the same end date are left blank.
- Financial facts and AI review displays are tied to the selected company, including while a request is loading. The balance-sheet description now says that facts share a reporting date but can come from different filings, and labels the current debt figure as a component rather than total debt.
- Financial utility and backend financial tests passed; the production build passed. In the live browser, switching from NVIDIA to Microsoft cleared NVIDIA's values while Microsoft loaded. The model drive and market-price provider remain disconnected.

# Publisher ticker matching — October 26

- Publisher feeds now require a case-sensitive ticker token or a matching company name. MULL additionally requires ticker context (such as a dollar sign, exchange label, parentheses, or ETF/stock wording), since “mull” is a common word. This can miss casual lowercase ticker mentions, which is preferable to creating unsupported company links.
- Corrected one verified historical false MULL association for an Oregon data-center article, while preserving its original market-news evidence and all alert states. The correction was restricted to the exact story after confirming no alert or saved AI job referred to the attributed copy; the database was backed up first. Other historical attributions were not audited or rewritten.
- Three matching checks, one feed-ingestion check, and 83 research checks passed. The monitor was restarted and health passed. D: and stock-price sources remain unavailable.

# Market-theme coverage and AI status — October 26

- Market themes preserve all linked ticker associations when multiple saved records share one story URL, and only show verified active tracked tickers in the ticker list. Future-dated stories no longer appear in seven-day or 24-hour counts. Counts remain source activity rather than independent confirmation or market impact.
- Headline-only, old, unlinked, disabled, and offline review states now have distinct explanations; scroll-triggered automatic analysis is limited to items meeting the same age and substantive-excerpt gate as the backend. No unsupported article summary is promised.
- Eleven focused news/market checks and the production build passed. The refreshed live Market themes view showed linked tickers and correctly marked headline-only publisher items as too thin for automatic review. Local AI remains paused while D: is unavailable; stock prices remain disconnected.

# Historical issuer alert topic hints — October 26

- The topic filters now derive headline-match hints from linked, undated issuer releases, including alerts saved before topic tagging was introduced. No old alert, read/snooze state, notification, or rule is changed; publisher news and dated calendar events are excluded. These are keyword hints and may miss important developments.
- The live tagged-company view now shows five previously saved alerts, including Intel's Classiq release, rather than zero. The original All alerts view was restored after checking; unread count remained 82.
- The historical topic regression, eight existing focused-alert tests, six frontend filter tests, 83 research tests, and production build passed. The local monitor was backed up and restarted; health passed.

# Tagged company alert view — October 26

- Added a single filter for newly tagged earnings, deals, leadership, capital, risk, and AI infrastructure alerts. Tags are headline matches, not determinations of importance; old untagged releases remain in the full company view. The live inbox currently has no tagged alerts, so the new filter is empty until matching releases arrive. The original view and alert read state were restored after verification.
- Initial technical readings that meet a configured threshold now say they are initial readings rather than claiming a crossover without a prior value. Existing alert records were not rewritten.
- Five alert-filter tests, an initial-signal test, and the production build passed. The live monitor was backed up and restarted; health passed. No live market signals can be validated until prices are connected.

# Price source precedence — October 26

- A saved IEX quote from an older U.S. trading date no longer overrides a newer completed daily close in watchlists, portfolio calculations, or technical indicators. The old quote stays saved; same-session or newer-session IEX snapshots retain their existing precedence. Quote session dates use the New York trading date.
- Two precedence regressions, the existing intraday portfolio check, all 91 monitor checks, and 83 research checks passed. Folio was backed up and restarted, and service health passed. No real quote comparison was possible: live prices and daily bars remain unconnected.
- The local Reflexio research API and UI were not listening during this check, so no live price-sharing integration could be confirmed.

# Calendar fixture and monitor validation — October 26

- Repaired two calendar integration tests that depended on the real current date and the order of unrelated source calls. They now use a fixed source date and select mocked responses by source URL, preserving the original reminder and calendar assertions.
- All 91 monitor tests passed using permitted local test connections, including the corrected indicator checks and both calendar cases. No production calendar records, alerts, or credentials were modified by these tests.
- Local AI still needs the external D: model drive; live/daily stock prices still need a supported provider connection.

# Technical return and volatility accuracy — October 26

- Corrected 21- and 63-session returns to compare prices separated by exactly 21 and 63 sessions, requiring 22 and 64 closing prices respectively. The 20-session annualized volatility now requires 20 actual daily returns instead of displaying a partial or zero value on short history.
- Two new boundary/reference checks, 10 existing indicator checks, and 83 research checks passed. A broad monitor-suite attempt could not pass in the restricted shell because local socket tests were denied; two separate calendar fixtures also failed due to their date-sensitive expectations. These failures were outside the indicator checks and were not silently treated as passing.
- Live data currently contains zero saved daily price bars, and no completed research result matched the affected return/volatility labels. The verified local service was backed up and restarted; its health check passed. A direct attempt to use a no-account price source returned a non-CSV response and a 404, so it was not connected.

# Automatic news page refresh — October 26

- The first company-news archive page now refreshes in the background every 30 seconds, including the active search and filters. It retains existing content on request errors and ignores responses from obsolete searches or a concurrent load-more action. After older pages are loaded, automatic replacement is suspended to keep the reader's loaded pages in place.
- Clarified that the explicit analysis button queues at most 12 eligible stories. The production build and eight news-quality checks passed; the updated live page and explanatory text were verified after reload. A real changed source arriving during the 30-second interval has not yet been observed.
- D: is still unavailable; local inference and price-data connections remain outstanding.

# News reading and historical source review — October 26

- Long source excerpts are collapsed into a short preview with an accessible expand/collapse control. The complete saved excerpt remains available, and the original issuer or publisher link is unchanged.
- The renamed “Analyze shown stories” action can now queue explicitly selected older saved company excerpts; automatic scroll review remains limited to 48 hours. Existing source-specific work is reused. The live browser verified expansion and successfully queued the October 12 AMD Helion release; no completed analysis is claimed while D: is unavailable.
- One historical-news regression and 83 research tests passed, as did the production frontend build. The live service was backed up and restarted successfully.

# AMD official release excerpts — October 26

- Added AMD's official investor releases to the bounded source-text extraction already used for Intel. One missing release within the last 30 days can be filled per issuer-feed cycle; only AMD's official release host and path are allowed, and failures back off for one hour. Existing alert states and non-empty source text remain unchanged.
- The October 12 AMD Helion release now has 5,000 characters of official source text in the live News archive, verified in the browser. It is older than the automatic news review window, so a completed or automatically queued AI review is not claimed. Future recent releases with substantive excerpts are eligible for automatic review when the local model is available.
- Two AMD checks, three Intel checks, and all 83 research checks passed. The monitor was privately backed up and restarted; health passed. D: remains unavailable and prices remain unconnected.

# Intel official release excerpts — October 26

- For Intel's configured official RSS feed, Folio can fetch one recent release per feed cycle when the saved item has no excerpt. Only canonical Intel press-release URLs and the article's paragraph text are accepted; requests are bounded and failures back off. The source and existing alert/read state stay intact. The monitor was backed up before restart.
- The real Intel Classiq acquisition release was accessible and 5,000 characters of its official text were saved; no full-article or independent-news coverage is implied. Three focused extractor/security checks, two excerpt refresh tests, and 83 research tests passed. The local AI model on D: is unavailable, so completed inference remains unverified.
- TSMC's public financial calendar and Rigetti's official news RSS each returned HTTP 403 from Folio's connection and were not added as active sources.

# Issuer feed excerpt refresh — October 26

- When a connected issuer feed later supplies text for a previously empty saved news item, Folio now fills the missing excerpt on its next poll. Identity, source, date, prior non-empty excerpts, alerts and read states remain unchanged. Eligible recent stories can then enter the existing automatic local AI review queue. This does not fetch full articles or guarantee that a feed provides additional text.
- Verified two focused regression cases and 58 tracking tests (one skipped). Restarted the verified live monitor after a private database backup; its health check passed. D: remains unavailable, so local inference cannot yet be tested.

# Story-specific AI review status — October 26

- Startup and scroll-triggered review now recognize only dedicated, single-story jobs when checking whether a story already has an analysis. A market briefing containing the same story no longer prevents a separate review, and changing the model does not requeue existing dedicated work.
- News cards now display queued, running, and failed dedicated review status before a result exists. The live News view showed queued reviews on the matching Microsoft story and SEC filings after the verified monitor restart. Headline-only publisher items still skip automatic review because their source text is insufficient.
- A private database backup was created before restart; local service health passed. The model on D: remains unavailable, so inference and physical drive recovery were not tested. Prices remain unconnected.
- Validation: one new backend regression, 83 research tests, eight news-quality checks, and the production frontend build passed. The tests cover shared startup/scroll deduplication, a report containing the same story, and queued status association.

# Date-only calendar and AI evidence — October 26

- Date-only event cards, agenda, calendar export, reminders, and upcoming event checks use the source calendar date rather than treating stored placeholder times as announced event times. Federal Reserve and BLS dates use their New York source date. Queued date-only event evidence is repaired on startup without altering completed results.
- The live dashboard shows Microsoft's October 28 earnings entry as date only, and its queued brief no longer contains a fabricated confirmed time. The service was backed up before restart. Production build, 83 research tests, 14 calendar tests, two backend integrity checks, and cross-time-zone calendar checks passed.
- Older issuer date-only records do not retain their original workspace time zone; changing the workspace time zone later may make those historical records ambiguous.

# Focused company alerts and inbox — October 26

- Added six enabled all-company issuer-headline rules: earnings/guidance, acquisitions/contracts, leadership/board changes, dividends/capital actions, regulatory/clinical/operations, and AI products/infrastructure. Existing SEC, earnings, macro, technical, and broad company-release rules remain in place. The active count is now 20.
- Headlines can match multiple topics but produce one alert for each saved event. Topic matching is a keyword hint, not a materiality determination, and can miss important announcements; the broad all-company-releases rule remains enabled. Only issuer releases allowed by the existing feed/first-sync logic can create these alerts. Existing saved alerts keep their original categories and read/snooze state.
- Added persistent alert-type filters, ticker/text search, a shown-versus-saved count, and a scoped “Mark shown read” action that leaves currently snoozed alerts alone. Topic filters show newly tagged alerts; older generic company alerts remain available under All company releases. Long alert bodies now expand on request.
- The configured database received the six missing rules through an idempotent one-time setup, after a consistent private pre-change backup. The verified local monitor was restarted and its health check passed. The live browser showed all six rules enabled, the broad rule enabled, 129 saved alerts and 82 active unread alerts; filtering, search, and expanding/collapsing were checked without marking alerts read. The AI worker remains paused while D: is unavailable.
- Validation: eight focused backend tests, four alert-filter tests, six existing alert/deduplication tests, and 57 tracking tests passed (one additional tracking test skipped). The alert-filter checks include the scope of bulk read actions and preservation of snoozed alerts. The production frontend build passed. No new issuer release has yet been observed triggering a focused rule in the live monitor; headline matching and trigger behavior were exercised with isolated fixtures. Preview: `work/folio-focused-alerts.png`.

# Automatic external-drive model recovery — October 26

- Added a Windows local-runtime supervisor to the existing monitor. With local analysis enabled, it checks the explicitly configured model file every 30 seconds, waits through an absent drive, and starts the existing portable model launcher when the file is available. The original D: path, Llama alias, 8K context, and 2 GB disk reserve are preserved; no fallback model, weight download, or copy to C: was added.
- Dashboard startup now precedes model loading. The model-only launcher retains the 5 GB available-memory check and configured disk reserve, coordinates simultaneous launches with a named mutex, reuses a matching running model, and leaves an occupied/loading AI port alone. A confirmed live launcher process is retained rather than restarted because a wait takes longer than expected.
- Recovery respects the selected worker and analysis enable switch. Research keeps jobs queued while the managed runtime waits, wakes after readiness, and exposes an authenticated “Check AI again” action. The Overview now labels paused briefing work as waiting instead of displaying an active-generation spinner. Source health includes the local runtime's current state.
- Validation: all 13 targeted runtime/launcher checks and 83 existing research checks passed; Windows launcher syntax and the production frontend build passed. Checks cover simulated drive disappearance/reappearance, exact data-directory forwarding, model-only startup without a second monitor, resource-failure retry, disabled/remote workers, model mismatch, occupied ports, and duplicate-start prevention. These checks do not constitute a real inference run.
- Activated the change in the verified Folio service after a consistent private backup at `data/folio-before-runtime-upgrade.sqlite3`. The live browser shows waiting for D:, 12 saved jobs waiting for local AI, and a working recheck control. D: is still absent on the actual host, so physical-drive reconnection, model loading, and resumed inference cannot yet be verified. Live/daily prices still await credentials; the broader goal remains active.

# Calendar scopes, agenda and live backend — October 24

- Events now has company, tracking-group, entered-holding and core/tactical snapshot filters, literal company/event/source search, and an independent economic/Fed toggle. Leveraged fund views include the underlying issuer's dates without inferring current ownership. Filters and Month/Agenda choice survive reopening on the same browser; export follows the active calendar filters.
- Added a monthly agenda that opens on upcoming events, with an optional saved “Show past events” switch. Calendar chips and agenda rows open the selected date's source-linked details and available AI brief; “Next matching event” jumps to the next dated event. Imported calendar entries no longer receive the manual-event delete control.
- Fixed the snapshot's shared 1,000-item cap: all saved dated calendar events are included, alongside the newest 1,000 undated evidence items. Old calendar dates and near-term dates can no longer be crowded out by news or more distant scheduled events.
- The live monitor was identified by its port and exact workspace/data path, backed up consistently to private `data/folio-before-calendar-upgrade.sqlite3`, and restarted with local-service permission. Health returned ready. The browser now uses the full news archive endpoint and displayed 1,254 saved matching items, with no compatibility fallback. Microsoft's official investor calendar also polled successfully and supplied a date-only October 28 event; its local AI brief is queued, not completed.
- Validation: 14 focused frontend calendar checks and one database snapshot regression passed; the production frontend build passed. Live browser checks confirmed group filtering, economic/Fed opt-out, preference persistence after reload, next-event navigation, upcoming-only agenda, and archive results. Preview: `work/folio-calendar-agenda.png`.
- Remaining setup: the D: model path is still unavailable, so local AI is paused. Live/daily prices still need market-data credentials. The broader app goal remains in progress.

# News archive integration and runtime status — October 24

- Integrated the useful complete-company-archive change described in `Folio-Main-Chat-Handoff.md`: authenticated, parameterized server-side search with paging across all saved company stories and material SEC filing metadata; company/holding/core filters; story-versus-filing filter; and explicit matching-result counts. Search wildcards are escaped and page size is bounded. The handoff's separate source package, change report, and manifest were not present, so no private database or model settings were imported.
- The handoff's coverage board, freshness display, technical pulse, portfolio exposure, and Options Lab were compared against this project: the current app already contains the latter three. The complete archive was absent and is now added. The main app's existing Llama 3.2 3B D: configuration and current private database were preserved; the side-chat snapshot names a different Qwen model and was not used to overwrite them.
- The Events calendar reminder label now uses readable day/hour units and clarifies that date-only events receive calendar-day notices.
- Added a compatibility fallback for an older running monitor: News remains searchable against its latest 700 saved items and clearly states that full-history search starts after the monitor restarts.
- Integrated the handoff's stale-source treatment into the Overview and Source health views: SEC and issuer feeds older than two hours, and daily market-data sources older than four days, are labeled stale separately from setup or connection errors.
- Validation: `python -m py_compile backend/research/engine.py backend/server.py` passed; the production frontend build passed after the archive, fallback, and freshness updates. The Windows launcher was invoked without changing sign-in startup. It could not find the configured Llama 3.2 3B file at its D: path; File Explorer and this shell both showed no D: volume. It logged the local monitor as ready, but this restricted session cannot access the local port and the browser still reports connection refused, so live dashboard operation is unverified. C: reports 17.2 GB free; hibernation was already disabled, so no additional space was reclaimed.

# Date-only event reminders — October 24

- Date-only issuer earnings and company events now use the selected lead reminders as calendar-day notices: a 7-day and/or 1-day reminder when those intervals are selected, then the existing event-day notice. Folio never treats a date-only event as having an exact hour; a 1-hour lead is skipped. Choosing “No reminders” now suppresses these issuer-event notices.
- Validation: 58 tracking tests passed (one existing skip), including 7-day/1-day lead notices, time-scope language, and the disabled-reminder behavior. The two store reminder-deduplication tests passed. The broad monitor/API test module cannot fully run in this shell because localhost sockets are denied; two macro fixture assertions also refer to past dates.

# Microsoft earnings date in event calendar — October 24

- Added Microsoft's official Investor Relations page as a six-hour calendar source. Folio reads only the explicitly labeled upcoming fiscal-quarter earnings heading and its adjacent date, saves it as a date-only earnings event, and leaves event time blank. If the heading is missing or changes shape, the source reports an error instead of guessing.
- The official page currently identifies Microsoft's FY27 Q1 earnings date as October 28, 2026 ([Microsoft Investor Relations](https://www.microsoft.com/en-us/investor/default?DocType=Current&SortOrder=Date%20Ascending)). Live polling was not possible from this restricted shell; the new source becomes active after Folio's next normal restart.
- Validation: 57 tracking tests passed (one existing skip), including parser, poll persistence, date-only time handling, and malformed-page rejection; all 83 research tests passed; provider syntax compilation passed.

# NVIDIA issuer event calendar — October 24

- Added NVIDIA's official Event RSS feed to the six-hour calendar poll. The parser accepts only dated future events with recognized Pacific/Eastern time labels and investor.nvidia.com links, assigns earnings vs. company-event categories, and avoids replacing a user-confirmed event on the same day.
- NVIDIA's investor site links to its Event RSS feed and documents timestamped event entries on the calendar. The feed endpoint returns XML, which the research browser cannot render directly; the live polling request could not be validated from this restricted shell. The source and saved events will appear after Folio's next normal restart and successful poll.
- Validation: 55 tracking tests passed (one existing skip), all 83 research tests passed, and provider syntax compilation passed.

# Scheduled report alert noise reduction — October 24

- Scheduled reports no longer create per-run “sources saved” inbox alerts. The saved reports remain available in Reports, AI analysis continues to queue as configured, and the delivery outbox is unchanged. This keeps the inbox focused on actionable filings, company releases, calendar events, and price alerts.
- Validation: all 83 research tests passed, the production frontend build passed, and all 43 frontend tests passed. The running service could not be queried from this restricted shell because localhost socket access is denied, so the backend change will take effect on Folio’s next normal restart. D: is not exposed in this session.

# Windows build and model-drive check — October 20


# SEC radar source-only guard — October 20

- The scheduled Insider & SEC radar keeps filing metadata source-only. Recent SEC Form 4 filings now receive a deterministic summary from the issuer-reported XML transaction rows, including transaction codes, amounts, owner roles, and reported post-transaction shares, with the original SEC filing linked. Folio does not infer intent or market impact. The running service needs its next normal restart to load this backend change.
- Validation: `tests.test_research` passed (82 tests); `tests.test_tracking` plus `ProviderCase` passed (59 tests, one existing skip). Python syntax checks passed. The running service needs its next normal restart to load this backend change; no service restart or model inference was attempted from this shell.

# Progressive company-news rendering — October 20

- Company News now renders 50 stories initially and adds more near the end of the list as you scroll, with a manual “Load more” control. Search and scope changes restart at the newest page. The scroll-triggered AI observer attaches only to rendered cards and is refreshed as each page appears.
- The live Folio browser showed “Showing 50 of 700” after reload, down from the previous 500-card initial render. Production build passed and all 43 frontend tests passed.

- The updated frontend TypeScript check and production Vite build pass. A Windows desktop installer could not be rebuilt in this environment because Rust/Cargo and NSIS are not available on PATH.
- This shell cannot see D:, so the configured Llama 3.2 3B file and current free-space reserve were not rechecked, and no model restart or inference was attempted. The saved configuration still points to the user-selected model on D: with its 2 GiB reserve.

# Importable calendar export — October 20

- Added a one-click `.ics` export for upcoming events in the next 12 months. It follows the calendar’s selected category filters, keeps source-designated date-only events as all-day calendar entries, includes official source links, escapes event text, and folds long UTF-8 lines to the iCalendar line limit.
- Validation: all 7 calendar tests pass, including all-day/timed events, source links, past-event exclusion, escaping, and UTF-8 line folding. The full frontend suite passes (38 tests), and the production TypeScript/Vite build passes (1,611 modules).

# Bloom Energy event calendar — October 20

- Connected Bloom Energy’s official investor-relations event RSS calendar to the existing economic/company-event poll. It checks every six hours, stores dates as date-only events with official source links, and avoids adding a duplicate when the same company/date is already saved.
- Live poll succeeded against the official feed and found Bloom Energy’s Q3 2026 earnings call on October 22. Folio already had that event saved, so the poll correctly added no duplicate. The new scheduled polling code takes effect after Folio’s next normal restart.
- Validation: 42 tracking tests passed (one existing skip), 74 research tests passed, 36 frontend tests passed, and the production build passed. Bloom Energy’s official feed is listed on its [investor RSS page](https://investor.bloomenergy.com/investor-resources/rss/default.aspx). Broadcom’s official RSS endpoints still return HTTP 403 from this PC and were not connected.

# Issuer-announced company event dates — October 20

- Active issuer feeds now promote clearly scheduled investor days, analyst days, shareholder/annual meetings, developer or user conferences, and product launch/release/debut events into the saved calendar, alongside the existing earnings-date extraction. Detection requires a matching event type, explicit scheduling language, exactly one recognized future date with a year, and a date within the next 370 days; ambiguous or incidental dates are left as ordinary source items.
- Timed announcements retain their issuer time zone. Date-only announcements are labeled as date-only and use the existing event-day reminder behavior. The company-event category filter and automatic upcoming-event brief already cover these records.
- Validation: 40 tracking tests passed (one existing skip), all 74 research tests passed, all 36 frontend tests passed, and the production build passed. The running service needs its next normal restart to load the backend change.

# Material company-release alerts â€” October 19

- The hourly company-news collector now treats product launches/releases, commercial availability, contracts/orders, manufacturing or data-center capacity changes, and facility openings as alert-worthy when the user's Company release rule is enabled. Routine company webcasts, ordinary blogs, and general market roundups remain unalerted.
- Validation: `tests.test_tracking` passed (30 tests, one skipped), including positive material-release cases and routine-headline exclusions. Existing baseline and idempotent notification behavior is unchanged.

# Automatic market-story AI summaries â€” October 19

- Market Themes now queues up to four fresh, substantive RSS excerpts on each startup/scheduler cycle when local AI and automatic news analysis are enabled. Scrolling a story into view queues it immediately; startup and scrolling share stable per-story job IDs. Title-only or older-than-48-hour items are excluded from automatic inference.
- Story cards display validated source quotes, cautious AI interpretation, uncertainty, and the excerpt-scope note. The prompt forbids treating a source item as the cause of a stock or market move unless it explicitly says so.
- Validation: all 69 research tests, all 31 frontend tests, and the production TypeScript/Vite build passed. This runtime does not expose D: and no Folio service is listening on port 8765, so startup behavior against the configured external model and live rendered dashboard remain unverified here.

# External model drive startup recovery â€” October 19

- The Windows launcher now treats a missing or not-ready model drive as unavailable storage instead of throwing while it checks free space. It proceeds to start Folio and uses its existing local-AI pause notice so the dashboard and source monitor can open without the external model drive.
- Validation: PowerShell parser reports zero errors; the unavailable-drive branch was exercised with a nonexistent drive root and completed without stopping. The current tool environment does not expose D:, so a full desktop launch against the physical drive remains unverified.

# Live-session technical indicator continuation â€” October 19

- Close-based indicators now recalculate against the latest saved Alpaca IEX snapshot as a provisional current-session bar, including current-session high, low and cumulative volume. Daily history is not modified, and the previous-close source remains the basis for daily change.
- The Technicals page now distinguishes a timestamped live IEX snapshot from completed-close fallback data. Same-session breadth groups staggered ticker print times together rather than requiring identical timestamps.
- Added regression coverage for live provisional SMA and previous-close math, plus session grouping across different quote timestamps. Validation: 39 store tests and 31 frontend tests passed; TypeScript production build passed. The full monitor moduleâ€™s API tests could not bind localhost sockets under this restricted test environment. Live data behavior awaits the userâ€™s Alpaca connection.
# Validation record â€” Folio 0.3.0

## October 19 MACD crossover alerts

- Added bullish and bearish MACD signal-line crossover alerts, based on completed daily bars and only after enough price history exists for the 12/26 MACD and 9-period signal. The rules are seeded for all confirmed names and are also available individually in Alert setup. Alert copy gives the date and line values and labels them as technical context, not a forecast.
- Validation: all 32 tracking tests pass (one existing platform skip), including both crossover directions and duplicate suppression; all 31 frontend tests and the production build pass.

## October 19 automatic significant-move research

- With automatic move analysis enabled, Folio now queues source-grounded AI explanations for tracked names with a 5% or greater live IEX move or completed daily move, even if no matching notification rule exists. Existing custom rule-triggered moves at other thresholds continue to be analyzed. The AI scope labels live snapshots versus completed closes and does not claim that timing proves causation.
- Updated the research settings description and added regression coverage for an unconfigured-alert-rule move. Validation: all 70 research tests pass. This does not create a price feed; analyses still require a connected daily or IEX data provider.

## October 19 earnings-analysis quality follow-up

- Tightened both upcoming-event preparation and stored quarterly-facts analysis: the local model must compare the same metric across at least two dated periods before describing a trend, distinguish sequential from year-over-year comparisons, and treat a single value as a fact rather than an implication. When the supplied periods do not support a meaningful comparison, the prompt now directs the model to say so plainly.
- Added regression assertions for both automatic pre-event briefs and manual SEC earnings-fact reviews. Validation: all 69 research tests pass. The running service was not restarted, so existing saved analyses remain as they were; newly queued analysis uses the improved instructions after the app service restarts.

## October 19 automatic analysis quality gate

- Automatic news analysis now skips RSS records whose stored excerpt adds only the headline, publisher label, or similarly thin text. This applies to both startup queueing and scroll-triggered automatic analysis; manually requested reviews remain available. Substantive excerpts continue through existing quote and citation validation.
- Added coverage for title-only rejection, substantial-excerpt acceptance, and both automatic entry points. Focused research suite: 67 tests passed.
- Current D: model file was rechecked at 2,019,377,696 bytes. C: has only 0.26 GB free and D: 1.55 GB free; do not restart the monitor/model from this session. The live Folio News view currently reports local AI enabled, but this code change will take effect when the service is next started.

## October 19 source-feed continuation

- Corrected SEC health messages to distinguish transient source/network failures from identity problems. Per-issuer errors now identify DNS, timeout, or secure-connection failures when available and say Folio will retry; the aggregate status directs the user to per-issuer health rather than asking them to reconfirm verified identities. Seven focused provider tests pass. The scheduled SEC pass recovered IONQ; single read-only checks to the official IONQ and Snowflake submissions endpoints both returned the matching company names.
- Added Census Bureau Economic Indicators to the one-click official macro-feed setup beside BEA and EIA; its first RSS poll succeeded and imported evidence. The source covers the Census economic-indicator release feed, with links to original releases. Its UI describes it as RSS context, not a complete economic calendar. The Census Bureau documents its feeds [here](https://www.census.gov/about/contact-us/feeds.html).
- Updated Overview source health so an SEC polling error reads â€œSEC needs attentionâ€ and exposes the sourceâ€™s latest reason, instead of being mislabeled â€œSEC setup.â€ Verified in the rebuilt live dashboard.
- The production frontend build passed and all 18 frontend analytics tests passed. Current C: free space is still under 5 GB; local AI remains paused.

- Added Broadcom's official investor-relations RSS feed. Its endpoint returns HTTP 403 from this PC, so the saved feed is paused and does not retry. Folio now automatically disables company feeds when a 403 is returned, records a clear paused reason, and unwraps URL errors that contain the HTTP response. SEC and other working issuer/publisher sources remain available. The verified Broadcom feed listing is [Broadcom RSS feeds](https://investors.broadcom.com/rss-feeds).
- Six focused provider tests and 27 tracking tests passed, including direct and wrapped HTTP 403, and ensuring other errors do not disable feeds. The local Folio API is healthy and the dashboard is open. Current source state: six enabled issuer feeds, five previously paused issuer feeds plus Broadcom paused, and SEC remains connected.
- C: fell to approximately 20 MB free during the service restart. The service was brought back with the lightweight dashboard/source monitor; Qwen remains paused below its 5 GB safety threshold. News/filing AI jobs are queued (58 waiting, 26 completed), not currently processing. No files were deleted. Free at least 5 GB on C: before relaunching local AI.

## October 19 continuation update

- Hardened automatic news/filing analysis recovery. A temporarily unreachable local model now leaves jobs queued; Folio probes for the selected model periodically and resumes processing when it returns. Saved connectivity-only `URLError` jobs are requeued on restart, while citation/source validation failures remain errors for review. The complete suite passes with 146 tests and one existing skip. On restart, the saved 42 connectivity errors were restored to the queue; current state is 56 queued, 26 completed and zero connection errors while Qwen is paused for disk space.
- Updated the Windows desktop launcher so Folio remains usable when the drive has less than 5 GB free: it starts the local dashboard and source monitor but leaves Qwen stopped. The available-space reason appears on the Overview screen and points to research settings; it clears when the launcher next starts AI with sufficient space. Confirmed on this PC at 1.76 GB free: the live Folio API returned healthy, SEC and six issuer feeds connected, and the browser displayed the notice with the saved watchlist, 13 alert rules, upcoming events and source-linked company signals. The Windows PowerShell launcher parses successfully; all 144 Python tests (one existing skip), all 18 frontend tests, and the production build passed.
- Replaced the blocked NVIDIA company-feed endpoint with NVIDIA's official press-release RSS and confirmed a live poll saved its October 19, 2026 release. Bloom Energy's official RSS returned HTTP 403 to Folio's collector, so it is paused with the reason shown in source health; its SEC and publisher-news coverage remains available. The saved private database backup was refreshed after these changes and passed SQLite integrity checking.
- The current Windows workspace is set for six enabled company feeds and five enabled topic feeds. Five company feeds plus the BLS CPI feed remain paused after HTTP 403 responses. Exact source health and last-success times are available under Settings â†’ Source health.
- Space check: C: reported 2.0 GB free after the stopped launch attempt; the user said they would free 5 GB, but that space was not available at the latest check. The monitor/model files remain preserved.
- Research queue currently has 52 jobs waiting and 26 completed. Automatic analysis resumes when Folio's local monitor is started; this sandbox cannot keep its background processes running after the verification session.
- Windows launch check: starting Qwen from this session reduced reported C: free space and the Folio page remained unreachable from the available browser session. I stopped the attempt and added a 5 GB preflight to the Windows launcher; a test at 2.0 GB correctly stopped before model startup and displayed the disk-space requirement. The service still needs a real Windows desktop launch after the user frees space.
- Added and verified a branded **Folio Market Desk** desktop shortcut to the Windows launcher; the existing sign-in shortcut remains configured to start monitoring quietly.
- Added a **Financials â†’ Analyze earnings** action. It queues an AI review of up to four stored quarterly SEC CompanyFacts periods, uses each original filing URL as its citation, rejects non-SEC-eligible instruments, and explicitly avoids unsupported consensus or stock-move causation claims. The full Python suite passes (144 tests, one existing skip); frontend tests pass (18), and the production frontend build passes. The new screen was visually checked in a network-disabled browser preview using a private database copy; the control queued successfully there. Live AI inference was not tested because the local model/server cannot remain reachable in this session.

Validated October 18, 2026; this is a local personal monitor under setup, not a completed seven-day production acceptance.

## October 18 continuation update

- The Mac now runs the official Qwen3 4B Q4_K_M local model in place of the default 1.7B model, with an 8,192-token context. Its 2,497,280,256-byte GGUF passed the Qwen Hugging Face SHA-256 check (`7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`). The 1.7B model remains available as a fallback.
- Folio discovered and selected `qwen3:4b`, then completed a real source-cited company-news analysis through the app. That run took 45 seconds and passed quote/citation validation. It summarized a headline-only excerpt; analysis quality still needs human review, and this local model is not a frontier research system.
- The Mac launcher now starts the monitor with the portable-runtime setting and opens the installed or built Folio app. It prefers 4B and falls back to 1.7B if the larger file is absent.
- Folio's saved report destination is now the **Daily briefing setup** chat. The app opens that chat for manual copy/paste; unattended posting remains unsupported.
- Latest checks: 141 Python tests and 18 frontend tests passed; the production frontend build and Mac app/DMG build passed. The DMG checksum and disk-image verification passed. The source package excludes private workspace data and the model/runtime.

## Configured personal workspace

- 86 records: **81 verified active**, two sold (INTW/FBL), three unresolved (ABB listing, Solaris Energy, Atepilat). Original overlapping groups and four open themes are preserved.
- 20 reported core and eight tactical names are labeled as the October 10 ownership snapshot. **Zero entered positions**; no shares, prices, cost bases or trade fills were invented.
- VCX, BNKU and NOWL identities were corrected from primary issuer sources; ETF trust CIKs are not used for underlying-company filing alerts. Leveraged instruments have explicit underlying-company news context.
- **13 enabled alert rules**: filings, company events, earnings reminders, RSI below 30/above 70, absolute daily move â‰¥5%, volume ratio â‰¥2, 20-session drawdown â‰¤âˆ’15%, SMA20/SMA50/52-week average crosses, and new 252-session highs/lows. Technical rules await price history.
- **16 enabled report calendars**, including delegated Saturday 11:30 sentiment and quarterly Jan/Apr/Jul/Oct 28 at 19:30 New York time. Missing-source reports remain partial/blocked.
- Supplied SEC identity is saved privately. Live checks succeeded for **65 eligible issuers**, with 6,500 historical filing metadata records observed at initial setup and no baseline notification flood.
- Eleven official company feeds are configured. Google AI Blog (Alphabet underlying) and Meta Newsroom add broad AI/company context as quiet research news; Oracle investor relations adds company releases. These three sources passed live fetch/parser checks. Google and Meta editorial posts do not each create a company-event alert, and GGLL news is labeled as underlying-company coverage. This remains partial company/news coverage.
- META, BE and RDDT upcoming earnings conference calls were independently checked against issuer announcements and saved with source links. Call times are not represented as exact release times.

## Checks

- **137 automated Python checks passed.** They cover holdings math, identity versus ownership, source baselines, deduplication, restart persistence, backup recovery, schedules/DST, quiet hours, snooze/read state, authentication/origin checks, private credential storage, original-SEC-document extraction, inline-XBRL suppression, bounded AI validation repair, exact quotes, imports, PDFs, simulated encrypted-push behavior, the one-click news-analysis route, and recent-return/volatility/ATR indicator calculations.
- A focused provider regression check passed after preserving SEC document subdirectory paths in filing links.
- Technicals now has a â€œMarket pulseâ€ across confirmed tracked instruments: advancing/declining latest closes, distance above/below the 252-session average, RSI outliers, and â‰¥5% daily moves. Incomplete price data is labeled with coverage rather than treated as a zero or a whole-market signal. The live browser showed the no-price state accurately after the user chose filings and issuer news only.
- The Technicals table also reports 20/50/252-session trend alignment, 21/63-session returns, 20-session annualized realized volatility, and 14-session ATR as a percent of price. The indicators use existing completed daily bars and report unavailable values when the required history is missing. Nine focused indicator tests, all 137 Python tests, and the production frontend build passed after this addition. The updated Mac installer and source archive passed integrity checks.
- The Market pulse also includes a group trend map: breadth above the 50-session and 252-session averages, median 21-session return, and median realized volatility for each tracking group. Groups intentionally overlap; sold, unverified, and missing-history names are handled separately. Three focused aggregation tests and the production frontend build pass. Readings require daily price history, which remains disconnected in the configured workspace.
- The Portfolio view adds largest position, top-three weight, effective position count, and priced exposure by saved group, followed by per-position 252-session average distance, 52-week range, 21-session return, RSI, and drawdown. Missing data is disclosed, and overlapping group percentages are not presented as additive. Two focused aggregation tests pass. All ten frontend analytics tests and the production build pass; the refreshed Mac app, private backup, and shareable source archive passed their integrity checks. Holdings and prices remain manually entered.
- The Options Lab is included in the production frontend and Mac app. It computes expiration payoffs for long/debit/credit option structures, covered calls, protective puts, cash-secured puts, long straddles, and long strangles, and compares them with cash shares, smooth and volatile-path 2Ã— proxies, and simple margin exposure. The volatile path adds alternating 5% daily log-return swings while preserving the same ending share price, illustrating path dependence; it is not a backtest or forecast. Option marks are manual because no options-chain provider is connected; no quote accuracy or live option data is claimed.
- Optional options analytics now combine position delta, gamma, theta, and vega across the selected legs; show a Blackâ€“Scholes reference net premium and 1Ïƒ expected move; and estimate risk-neutral probability of finishing past break-even or across both profitable tails for long volatility positions. Implied volatility is entered manually, and model assumptions/limits are shown inline. The focused Node suite covers the Blackâ€“Scholes reference case, multi-leg scaling, credit-spread probability direction, and straddle/strangle tail probability; all 17 frontend analytics tests pass.
- Options comparisons now accept a maintenance-margin percentage, estimate the end-of-term price below which the position would fall under that threshold after modeled interest, and flag scenario terminal prices below maintenance. A focused test covers threshold math, breach detection, and a zero-price loss. This is an end-of-period sensitivity, not an intraday path or broker liquidation model; the margin P/L line remains a hold-to-expiry comparison and may be unreachable after an actual broker liquidation.
- Payoff rows now show return as a percentage of the same account capital for cash shares, both 2Ã— illustrations and margin. Option returns use debit for long/debit positions and maximum loss exposure for credit spreads, correcting the prior misleading â€œreturn on credit receivedâ€ denominator. The return calculation handles missing/zero capital explicitly; all eleven frontend analytics tests pass.
- The Options Lab now has an outperformance map showing how many of its nine illustrative expiration-price cases leave the selected option structure ahead of the smooth 2Ã—, volatile 2Ã—, and leveraged-share comparisons. It uses equal starting capital and clearly labels the counts as scenario coverage rather than probability. A focused test checks strict wins, ties, and invalid rows.
- Options Lab also includes covered calls, protective puts and cash-secured puts. The payoff engine adds the required share exposure or strike collateral to P/L and buying-power estimates, shows share-backed maximum loss, and adjusts position delta for shares. Long straddles and strangles combine both long option legs, show both break-even tails, calculate combined-premium risk, and estimate probability across both profitable tails. Focused tests cover these payoff shapes and probability bounds alongside the earlier structures.
- Settings now include per-computer notifications with permission, test, pause, duplicate suppression, quiet-hour handling, and a quiet initial baseline. Installed desktop builds use Tauri's native notification plugin on macOS and Windows; web use retains the Web Notification API. Native clients can poll the connected service while hidden. Desktop settings also offer opt-in sign-in launch, tray hiding on window close, and a tray Quit command. Current Mac desktop compilation and packaging pass; actual tray interaction, startup launch, OS permission prompts, and delivery still need direct macOS and Windows runtime verification.
- The News screen now has one-click, source-by-source local analysis for up to 12 recent visible issuer/publisher excerpts. The backend rejects stale/missing excerpts, verifies stored event IDs, and tailors each prompt to the configured investor universe and core-versus-tactical roles. Existing source-quote and citation validation still gates publication; this flow uses stored headline/excerpt content, not full articles or SEC filing text. The one-story Qwen3 1.7B smoke test returned citation-valid structure, but its inference still needs human review.
- Market Themes now offers one-click synthesis of the latest 24 hours of company and market evidence through the existing market-briefing report, then opens that saved report with its source ledger and AI result. The analysis prompt now focuses on the user's AI compute, semiconductor, cloud, optical-networking and power universe, distinguishes reported holdings from watchlists, and requires source facts to stay separate from possible sector spillovers and downside. A migration updates only this saved briefing guidance while preserving the user's report time, enabled state and calendar settings. Unit tests verify source inclusion, personalization, and schedule-control preservation. The active local service was restarted; its research API confirms the new prompt and 16 saved schedules.
- Prior desktop and 390 px phone checks covered holdings, events, rules, saved read state, News and Reports. Test fixtures used a separate marked workspace; no test holdings or synthetic news were added to the real database.
- Local Qwen3 1.7B inference ran on this 8 GB Apple Silicon Mac using the portable official Ollama runtime. Model SHA-256 matched its official registry manifest. A short synthetic source produced validated quotes, cited reasoning and uncertainty in approximately 29 seconds on the measured cold run.
- Early real NVIDIA filing attempts failed validation and published no output. A later run using constrained source quotes passed provenance checks; the small modelâ€™s reasoning remains limited. Selection was then corrected to skip the table-of-contents heading and prefer the actual Management Discussion section. See the release result below for the final check. Automatic filing analysis labels its selected-narrative scope (up to 12,000 characters) and does not claim a full filing review.

## Device and integration limits

The Mac monitor and local AI run here. The Windows PC is not connected. The source includes startup/worker/build workflows; PC installation, a Windows installer, private Tailscale synchronization and actual iPhone push remain unverified. The portable model/runtime are outside the source ZIP and installer.

The free market-data key is still needed unless entered through Settings after this record. Free end-of-day prices and hourly publisher metadata do not provide complete real-time monitoring. Supported issuer/SEC feeds add their own publication and polling latency.

Automatic delivery into Daily briefing setup is not connected. The outbox supports copy/export and stores the destination; copying does not prove delivery. Existing chat schedules were not changed. Live X Following, Google Trends, unusual options, analyst changes, consensus earnings and comprehensive 13F ownership are not connected. Manual imports do not establish live coverage. Comprehensive X synthesis and automatic thesis evaluation are not claimed.

A seven-day observation of the configured primary service remains outstanding. Public distribution signing/notarization is not included.

## Final release result

- Final source checks: **139 Python tests ran with 6 skipped and no failures**, fifteen frontend analytics tests passed, the production frontend build passed, and the current Tauri Mac target compiled. The rebuilt Apple Silicon DMG, source ZIP, configured private backup, and tracking CSV passed SHA-256 checks; `hdiutil verify` confirmed the DMG. Native tray interaction, sign-in launch, notification prompts/delivery still need direct macOS and Windows runtime verification; Windows packaging requires a Windows build host.
- The final actual NVIDIA 10-Q Management Discussion narrative run completed successfully through the running service. Its short selected source quotes and citations passed the same provenance validation used in the app; qualitative reasoning, uncertainty, model and partial-excerpt scope were saved. This verifies the integration on one public filing, not the correctness/completeness of arbitrary financial analysis. The small model produced a repeated quote and a brief inference, demonstrating its quality limits. Exact quotations do not independently verify the issuer's assertions.
- You chose **filings and issuer news for now**. No market-data key is required for those connected sources. Daily prices and technical rules remain visibly awaiting data; no price or intraday coverage is claimed.
- The private configured backup and shareable source package are generated separately. The backup contains private contact/report information. The source package excludes runtime data, credentials, access keys, the downloaded AI runtime and model.
- Daily-move explanations are now scheduled automatically when local AI is enabled: for fresh daily-price alerts, Folio gathers the dated price move plus nearby issuer/company news and broad macro context, then asks the model to distinguish sourced facts from inference and avoid claiming that timing proves causation. Stable job IDs prevent duplicate analyses, and the scheduler limits each pass to four items. This feature has no current price input because the optional market-data connection remains off; it will activate when daily bars are available. Research tests (56) and frontend tests (18) passed, and the production frontend build passed.
- Current live dashboard check (Oct 19): service healthy, SEC connected with 65/65 mapped issuers responding, six company feeds connected, 81 verified instruments and 13 active rules. C: has approximately 1.4 GB free, below the 5 GB local-AI startup safeguard; AI analysis remains paused until disk space reaches that threshold.
- Folio now seeds the official Federal Reserve press-release feed on service startup using insert-only behavior, so reconnecting does not override an existing user pause. The four-feed official macro preset also includes the Fed alongside BEA, EIA, and Census. The active service was restarted on its existing data folder; the Fed source is enabled and checked successfully, with its recent FOMC statement, September projections, minutes, and other releases stored as linked evidence. The focused tracking suite passes (28 tests, one skipped); the production frontend build passes.
- C: reached approximately 2.6 GB free after the user began freeing space, still below Folio's 5 GB local AI safeguard. The source monitor continues to run; local model analysis remains paused.
- Oct 19 continuation: Integrated the official BEA release calendar into the live economic events view, with this-year and next-year schedules parsed in America/New_York time and refreshed periodically. The active Folio service previously confirmed 48 upcoming releases. Auto-synced BEA entries cannot be deleted from the calendar UI; manual company events remain removable. The [BEA Release Schedule](https://www.bea.gov/news/schedule/) is the source link. BLS calendar access remains unavailable to the monitor (HTTP 403), so the app does not claim BLS coverage. Disk check shows 2.97 GB free on C:, below the 5 GB safeguard; local AI remains paused. Production frontend build passed and all 68 monitor/API tests passed in the project virtual environment; the complete backend suite passed (155 tests, one skipped), and all 18 frontend analytics tests passed. The local API health check reports Folio 0.3.0 healthy.
- Oct 19 continuation: Connected the official Federal Reserve FOMC meeting calendar alongside the BEA economic release schedule. The live service now stores 10 FOMC meetings through December 2027 and 48 upcoming BEA releases; both sources report healthy status and refresh every six hours. Fed meeting items are date-only, because the official page does not state the policy announcement time; reminders fire once on the local meeting date. Added a seeded, user-toggleable macro-calendar alert rule (14 active rules), preserved BEA/FOMC entries from accidental deletion, and updated the Overview and Events views. BLS schedule access remains HTTP 403. Backend regression: 157 tests passed with one skipped; frontend analytics: 18 passed; production build passed. Live dashboard reopened and verified. C: currently has about 4.37 GB free, still below the 5 GB local-AI safeguard; AI analysis remains paused.
- Oct 19 model setup: Selected the user's existing Llama 3.2 3B Instruct Q4_K_M GGUF on D: (2,019,377,696 bytes, 19.1% smaller than the former Qwen file), pinned its setup fingerprint, and configured the normal Windows launcher to read private data/local-ai.json. No model weights were downloaded or copied. Removed only Folio's superseded 2,497,280,256-byte Qwen download on C: after two local checks succeeded; a private SQLite backup was saved first. The new setup checks for 2 GiB free on the app drive and 5 GiB available physical RAM before a fresh model load, uses one 16K context slot, and pauses clearly if the external drive is absent. Windows paging settings were not changed. Phi 3.5 failed its 16K-context trial on a roughly 6 GiB KV-cache allocation, so it was not selected for Folio. Added a conservative numeral-presence gate, pending-job model switching with original attribution, and auto-news deduplication across model switches. All 161 backend tests pass (one skipped); launcher syntax and repeat opening verified. The live API shows llama3.2:3b ready, automatic news/filing analysis enabled, and a real Week ahead queue result completed with the new model. Historical results retain their model attribution. Current model decision notes and a self-contained multi-model implementation prompt for the other chat are saved beside the project. C: had about 2.9 GB free at the live check; the separate Windows paging file is about 8 GB. Earlier disk-pause status entries above are superseded by this working configuration.
- Oct 19 memory follow-up: the current service log shows the 16K prompt-cache allocation failed on this PC. Reduced the configured Llama 3.2 context to 8K to lower peak cache use; this needs an actual local inference check after the PC's free-space reserve is restored. The old successful 16K verification above applies to the earlier hardware state and does not prove the current configuration is ready.
- Oct 19 market-data follow-up: added optional Alpaca IEX snapshot polling, minute-bar storage and a 1D chart API, with private local credential storage and explicit single-exchange coverage labels. Price-above/below rules now fire once per session on an observed live IEX threshold crossing; quote timestamps become date-stamped and marked stale after 15 minutes. The database still has no Alpaca key, so these live features remain opt-in until credentials are entered in Settings. Python syntax checks, focused quote/alert/provider tests, move-analysis tests, the full frontend test file (18 passing) and TypeScript build checks pass. A production bundle and real provider/model run remain unverified because C: has 0.24 GB free, below Folio's 2 GB start reserve; D: has 1.55 GB free. Automatic news and filing analyses and all 16 schedules are still configured in the saved database.
- Oct 19 continuation: Windows Settings now encrypts saved provider keys with current-account DPAPI protection, while retaining compatibility with old credential files until they are resaved. Live IEX daily-move threshold alerts now enqueue the existing source-grounded AI analysis as an explicitly intraday snapshot, with a freshness window centered on the quote time and no causal claims from price alone. Focused tests cover one-alert deduplication, the AI evidence label and prompt, and DPAPI save/load; all four passed. No Alpaca credentials are configured, inference is still paused by low C: space, and no live provider or model run is claimed.
- Oct 19 continuation: Added a distinct automatic earnings-date preparation setting. For a confirmed earnings event on an active tracked symbol within the next seven days, Folio queues one stable-ID brief with that event, up to eight recent quarterly SEC facts and up to 45 days of available company news/filings. Its prompt discloses absent consensus, guidance or reaction evidence and prohibits outcome predictions. Five focused research/earnings tests, TypeScript compilation, and 18 frontend tests pass. Runtime inference remains unverified: this session reports less than 1 GB free on C: and the external D: model path is not mounted.
- Oct 19 startup/runtime check: Registered and verified the current Windows account's `Folio Personal Market Monitor` logon task (hidden background launcher, three retries). The local Folio dashboard is visibly open with the 81-instrument list and alerts. Its current health view reports AI paused because the D: model path is unavailable, no market-data credentials, and external issuer/SEC feeds failing to refresh in this environment; no live prices or fresh source retrieval are claimed. The task has not yet had its first sign-in run.

- Oct 19 AI output-quality follow-up: source-citation validation now rejects repeated facts, repeated reasoning points, and repeated uncertainties after case/whitespace/punctuation normalization. The local model prompt explicitly asks for distinct items; the existing one-repair path will request a concise corrected result before publication. All 65 research tests pass and backend syntax checks pass. The broader 174-test run completed with 14 API integration setup errors because this restricted Windows environment denies local socket binds (WinError 10013); one platform-specific permission test was skipped. The already-running app has not been restarted in this environment, so this backend change will take effect at its next normal service restart.
- Current live-session check supersedes the older startup note above: the configured Llama 3.2 3B model file exists on D: at its expected 2,019,377,696 bytes, and Folio's News view reports Local AI enabled with automatic in-view review. Overview showed SEC connected and six issuer feeds connected after refresh. Prices still have no provider credentials, consistent with the saved optional-prices setup.
- Oct 19 news-review quality follow-up: the backend and News view now share a substantive-excerpt threshold for automatic analysis. Headline-only or publisher-label-only items are skipped in startup, bulk, and scroll-triggered AI queues, with a visible ï¿½Headline only ï¿½ auto-review skippedï¿½ badge; manual per-item analysis remains available. Added matching frontend coverage. Validation: 67 focused research tests, 20 frontend tests, and TypeScript no-emit check pass. Production Vite build remains unverified because Vite receives Windows `EPERM` resolving the readable existing `src/main.tsx` before transforming any modules. The running dashboard was not restarted. The configured model file is present on D:, but C: remains too low for a safe local-AI restart; prices still await a provider key.
- Oct 19 launcher storage follow-up: Windows startup now checks the configured model file's drive for its free-space reserve, rather than checking the Folio install drive. With the model on external D:, the health gate is tied to D:; the current D: free space is 1.55 GB against the configured 2 GB reserve, so startup still keeps inference paused safely. PowerShell parser check passed; no services were restarted.
- Oct 19 production-build follow-up: Vite's default Windows realpath path failed with EPERM in this environment. Enabling symlink preservation plus a local pnpm scheduler alias avoids that restricted call without leaving an external scheduler import. Final production Vite build passed (1,605 modules transformed), the TypeScript no-emit check passed, and all 20 frontend tests passed. Existing live services were not restarted.
- Oct 19 MACD addition: daily-close indicators now include standard 12/26 MACD, 9-period signal and histogram, displayed on Technicals and company details and included in source-grounded AI context. UI shows history-building until the signal is available (34 sessions). Ten indicator tests pass; TypeScript check, production build and all 20 frontend tests pass.
- Oct 19 external-drive space request: removed only the 635 MB already-deleted Docker Desktop installer from D:'s recycle bin; active research data and model directories were not changed. D: now has 2.14 GB free against the configured 2 GB reserve; C: remains at 0.25 GB. The Windows launcher now has a Microsoft.VisualBasic available-memory fallback when CIM is unavailable. A launch attempt confirmed the configured Llama GGUF loaded from D: and processed a queued task, but the Folio API did not pass its final startup health check (Folio did not start), so dashboard/API readiness and ongoing model service remain unverified in this session.

- Oct 19 current browser verification: Folio's News dashboard is open at 127.0.0.1:8765 and shows 707 saved items, 12 alert rules, and Local AI enabled with llama3.2:3b. The saved News view still contains old model analyses of headline-only publisher entries; the recently added substantive-excerpt gate has not been confirmed running on this dashboard, and those saved analyses were not altered. Daily prices remain missing without provider credentials; SEC filings, company news, earnings and macro calendars are shown as partial coverage, while several other sources remain missing. This shell session cannot currently read D: to recheck free space or model availability; the 2.14 GB D: reading above was verified during the prior cleanup step. 

- Oct 19 saved-analysis quality follow-up: historical single-source publisher AI results are now detected when their stored source contains only the headline or a thin excerpt. In News and Reports, Folio labels these results 'limited evidence' and collapses their claims by default while preserving the saved output behind an explicit disclosure. Substantive excerpts and multi-source analyses display normally. Frontend suite: 21 passed; TypeScript and production build passed (1,605 modules); backend auto-review checks passed (2 focused tests). The dashboard needs a reload to show the rebuilt frontend; current browser still showed pre-existing weak analyses before the change. C: remains near 0.21 GB free, D: was verified at 2.14 GB free, and the configured Llama 3.2 3B GGUF exists at its expected size on D:. No process restart or model reload was attempted.

- Oct 19 automatic technical-signal analysis: Folio now queues one source-linked local-AI brief for fresh RSI, moving-average, MACD, drawdown, and 52-week technical alerts, with a separate setting to disable this feature. Each brief explains the deterministic indicator reading, pulls nearby issuer/company and broad-market excerpts, and distinguishes dated context from inference without forecasting or trade advice. Dedicated research suite: 72 passed; frontend suite: 31 passed; TypeScript and production Vite build passed (1,610 modules). The full backend discovery run executed 185 tests but 14 local-API tests failed because this shell blocks loopback sockets; seven tests were skipped. The rebuilt frontend and backend changes have not been activated in the running service.
- Latest filesystem check in this turn: C: has 12.56 GB free, above Folio's 5 GB local-AI safeguard. D: is not mounted in this shell session, so its configured 2 GB reserve and model path could not be rechecked; no D: files were changed.
- Oct 19 event-preparation expansion: the automatic seven-day pre-event research queue now covers dated company events such as investor days and product announcements as well as earnings. Earnings retain their SEC-fact comparison brief; other company events receive a scoped event-and-news brief. The News tab now lists both kinds under Upcoming events. Research tests: 73 passed; frontend tests: 31 passed; TypeScript and production build passed (1,610 modules). The runtime was not restarted.
- Oct 19 earnings-evidence follow-up: automatic pre-earnings briefs now select only SEC-linked quarterly facts whose metric and unit can be compared across at least two explicitly dated reporting periods. They exclude one-off values and non-SEC links from trend context, and still leave evidence capacity for up to six recent company news/filing items. Focused research suite: 74 tests passed. The running backend was not restarted, so the change will take effect on its next normal restart; D: is not mounted in this shell to verify the current model reserve.
- Oct 20 review-safety follow-up: Folio now identifies historical AI earnings-event analyses that cite SEC metrics from only one period and collapses their generated conclusions under a visible â€œlimited evidenceâ€ disclosure. The disclosure preserves the saved output but makes clear that multiple metrics from a single quarter cannot establish a trend. New earnings context now uses readable metric labels. Frontend suite: 33 passed; production build passed (1,610 modules); focused research suite: 74 passed. The changed source/build is verified, but after reloading Folio the active News â†’ Upcoming events cards still showed older â€œreadyâ€ conclusions without the new limited-evidence label, so runtime activation remains unverified. The Windows shell cannot inspect the service process through CIM.

- Oct 19 calendar clarity: Federal Reserve FOMC entries carry a meeting date rather than an exact decision time. The calendar's selected-day details now label these as Date only, and upcoming-event cards omit the synthetic midnight time. Earnings and other timed events retain their local time. Frontend suite: 34 passed; production build passed (1,610 modules). Live-service activation was not changed in this step.

- Oct 20 earnings-card verification: upcoming earnings cards now expose a separate SEC-reported quarter context with dated values, units, and direct SEC filing links; the display does not calculate growth or add estimates. Calendar meeting dates remain date-only. Frontend suite: 36 passed; TypeScript and production build passed (1,611 modules). The local dashboard is open on News, with local AI marked ready and 707 saved news items. Live quote credentials remain unconfigured, and this shell cannot see D: to recheck the configured 2 GiB model-drive reserve or perform a fresh model inference.

# Broader high-impact company-release alerts â€” October 20

- Expanded the existing material headline filter to include company disclosures about accounting restatements and material weaknesses, cyber incidents, recalls, clinical-trial results, major legal/regulatory outcomes, buybacks and dividends, strategic reviews, divestitures, restructuring, facility closures, financing events, and activist or proxy activity.
- Routine webcasts, shareholder newsletters, market roundups, and company blogs remain outside the alert filter. The feed still stores source items in News; matching headlines only trigger inbox alerts when the Company release rule is enabled.
- Validation: 8 new high-impact examples and 3 routine exclusions passed directly; all 32 tracking tests passed (one platform skip).


# Windows model-memory check — October 19

- The Folio launcher now falls back to Windows' native GlobalMemoryStatusEx API when WMI and the .NET memory helper are unavailable, so it can distinguish an actual low-memory pause from an unreadable memory check. The pause message reports available physical memory when known and retains the existing 5 GiB safety threshold.
- Validation: PowerShell parser passed; the native check ran successfully and read 3.23 GiB available of 23.29 GiB physical memory, confirming that local inference should remain paused on this machine until memory is freed. The dashboard was opened and visibly loaded with Folio's market desk; no model was loaded.
- Automatic sign-in task registration was attempted through the launcher's Windows task API and the direct Task Scheduler interface; Windows returned Access denied. No task was registered. The monitor server was started for this session and Folio's dashboard was verified in the browser.

# Windows connectivity and sign-in startup — October 19

- With local access restored, verified the configured Llama 3.2 3B GGUF on D: (2,019,377,696 bytes), C: free space at 16.01 GiB, D: free space at 2.14 GiB, and the configured 2 GiB D: reserve. Windows reports 3.23 GiB available physical memory, below Folio's 5 GiB inference safety threshold, so the model was not loaded and Folio displays the measured pause reason.
- Refreshed sources in the live dashboard: SEC EDGAR checked 65 verified issuers with 0 unavailable; NVIDIA, AMD, Intel, Microsoft, Google AI, and Meta newsroom feeds connected; Federal Reserve, BEA, EIA, Census, and both publisher-topic feeds connected. BLS and several issuer RSS endpoints remain paused after HTTP 403. Prices still need the user's provider credentials.
- The local monitor is running and Folio's dashboard is open. Task Scheduler's CIM interface denied access, so the launcher now treats startup-task setup as optional. Added and verified a per-user Startup-folder shortcut for quiet sign-in startup, and updated its removal guide/script.
- The launcher now uses Windows GlobalMemoryStatusEx as a final physical-memory fallback and reports measured low memory accurately. PowerShell parsing passed for the startup and removal scripts. Dashboard and source refresh were visibly verified; automatic startup at the next sign-in has not yet been exercised.
- Launcher follow-up: when Task Scheduler cannot be queried, Folio now creates or refreshes its per-user Startup shortcut automatically; when a scheduled task is available, it avoids registering a duplicate shortcut. A manual launcher run completed with the fallback warning and exit code 0, and the Startup shortcut target was re-verified.

# Issuer earnings-date announcements — October 20

- Folio now recognizes future, year-specific earnings dates explicitly announced in tracked company feeds and adds source-linked earnings events to the calendar. It ignores conflicting dates and avoids deriving a date from publisher feeds or ETF-underlying stories.
- Explicit times are converted from the issuer's stated timezone. If no reliable event time is stated, the calendar labels it “Date only” and the matching enabled earnings rule can alert on the local calendar day.
- Validation: tracking suite 35 passed (one platform skip); frontend suite 36 passed; TypeScript production build passed (1,611 modules). The full backend discovery run includes unrelated failures in local HTTP API tests due to denied socket access and PDF tests due to missing `pypdf`.
- Restart Folio to activate the backend change. Runtime activation and live issuer announcement ingestion were not verified in this turn.
- Follow-up integration check: a mocked official issuer RSS poll now has a regression test proving it stores both the original company release and the date/time-normalized earnings calendar event with the issuer source link. The feed-to-calendar integration test passed.

# NVIDIA official press-release feed starter — October 20

- Added NVIDIA's official press-release RSS endpoint to the default feed set. Seed setup now leaves an existing ticker feed untouched instead of creating a duplicate; it also preserves paused legacy feeds.
- The configured local database already had one NVIDIA feed. After startup, the local database recorded a successful source check at 2026-10-20 04:12 UTC and new official NVIDIA release items. No duplicate NVDA feed was present.
- Validation: four focused feed seed/poll tests passed; frontend suite 36 passed; TypeScript production build passed (1,611 modules). The service health endpoint is currently unavailable after the launcher process exited, so ongoing polling is not confirmed.

# Treasury yield-curve evidence — October 20

- Added a six-hour collector for the Treasury's official daily par-yield table, including seven standard maturities, exact source/date, and deterministic changes from the previous reported date. Older source dates are requested only when needed for a comparison.
- The daily briefing includes Treasury observations up to seven days old, while other macro excerpts retain the normal one-day window. The analysis prompt labels the data as indicative bid-side par yields, notes that Treasury gives no exact publication time, and prohibits unsupported causal claims about equity moves.
- The initial collector failure came from rejecting the Treasury page's standard HTML doctype, not a DNS problem. After correcting the parser, a live poll succeeded on October 20, 2026; `treasury-yields` is healthy and the latest official table date is October 20. The briefing reports the latest 3-month through 30-year observations and their deterministic changes from the prior available table.
- Verification added for rate parsing, basis-point calculations, health/evidence persistence, and seven-day briefing inclusion. Windows reports Hibernate already disabled, Fast Startup unavailable, and no `hiberfil.sys`; C: has 20.02 GB free, so no additional space was recovered through those settings.

# Local model context protection — October 20

- The live local model log identified the cause of a failed 24-source market briefing: its request reached 8,690 tokens against the configured 8,192-token context. Local analysis jobs now cap evidence at 12 excerpts and 9,000 serialized characters, shorten oversized excerpts and instructions, and visibly label partial AI coverage while preserving the full report source ledger.
- Oversized HTTP failures are requeued once at startup after the saved evidence is bounded; legacy queued jobs are bounded again immediately before inference. A repeated failure stays visible rather than looping.
- Added regression checks for multi-source and single-source clipping, legacy queue clipping, one-time recovery, and visible scope notes. The research and tracking suites pass: 122 tests, one skipped.
- Folio was restarted with the configured D: model and the updated backend. The model endpoint reports `llama3.2:3b` ready; C: has about 20.04 GB free and D: has 2.14 GB free against its 2 GB reserve. Hibernate and Fast Startup were already disabled, so changing those settings reclaimed no additional space.
- The bounded market briefing was requeued once after the previous context overflow and then completed. It reviewed bounded excerpts from 11 of 24 source items, retains all 24 in the report ledger, and records its partial scope and uncertainties. The live dashboard shows 81 verified instruments, 14 active alert rules, SEC connected, six company feeds connected, local research active, and prices awaiting data credentials.

# Calendar event briefs — October 20

- The Events calendar now polls saved local-AI job status while open and displays the source facts, cited reasoning, and uncertainties directly under a selected confirmed earnings or company event.
- Calendar briefings apply the existing limited-quarter-evidence check and now also catch an earnings result that labels a restated reported figure as reasoning. In those cases the saved model output stays available behind a clear limitation disclosure.
- Verified the live META Q3 calendar entry and its saved AI job: the model repeated single-period EPS and net-income figures as “possible implications.” The calendar now labels this as a fact summary rather than an explanation and collapses the saved output by default.
- TypeScript and production build pass; frontend tests pass (39 total before the added regression, then 14 focused calendar/news-quality tests including the new fact-restatement case). The updated Folio calendar is open on the META event.

# Publisher context for automatic move reviews — October 20

- Automatic daily-move and technical-signal analyses now search saved publisher news for substantive excerpts matching the instrument ticker and a four-hour-before/24-hour-after event window centered on the live quote or daily close.
- The analysis excludes unrelated tickers and title-only/repeated-title RSS items, deduplicates evidence IDs, and keeps source-time matching and cautious no-causation wording. This lets Folio use news already collected in its research ledger to add context to price moves.
- Added regression coverage to the daily-move path for relevant publisher news inclusion and unrelated/headline-only exclusion. `tests.test_research`: 78 passed. This backend change takes effect after restarting the local monitor; the shell cannot access the running local service socket or process manager in this environment.

# Calendar polling efficiency — October 20

- Replaced the calendar's 15-second polling of the full Research Desk state with an authenticated `/api/research/event-jobs` endpoint that returns only event brief jobs and strips long source bodies the calendar does not render.
- Added backend data-shaping and route-dispatch checks. Research and event API route tests pass (80 total); calendar and news-quality tests pass (14); TypeScript and production build pass.
- The updated backend route and frontend bundle activate together on the next monitor restart. This keeps the real-time calendar status current without repeatedly downloading the larger news, reports, and evidence collections.
- For the currently running older service, the calendar falls back to the full research endpoint no more than once per minute; on the new service it uses the compact 15-second endpoint. Reloaded the live browser and confirmed the META brief and its fact-restatement warning remain visible through the fallback.

# Automatic news review check — October 20

- Read the saved research configuration and verified local AI and automatic news, filing, event, and move analysis are enabled for `llama3.2:3b`. The database held 102 completed analyses and no queued jobs at inspection; twelve feed sources reported healthy.
- The News desk already queues eligible substantive articles after a card remains at least 60% visible for 900 ms, and repeats that behavior for Market Themes. Analysis remains off for title-only excerpts. This confirms the requested scroll-triggered feature is active in the saved configuration; its displayed result appears after the local queue refreshes.
- Price data remains disconnected, so live quote and price-derived move analysis still require the provider setup selected in Settings. The external model remains configured on D:.

# Overview market briefing — October 20

- Folio's Overview now opens with the latest saved Market & AI briefing when available, including its first cited-source inference, an explicit uncertainty, model name, report time, and partial-review scope. Direct links open company news and the full report.
- Verified the current saved briefing is ready from `llama3.2:3b`, dated October 20 at 1:02 PM local time; the model reviewed bounded excerpts from 11 of 24 supplied sources. The full source ledger remains in Reports.
- Validation: TypeScript and production build passed; frontend tests passed (40); the updated dashboard visibly showed the briefing and its limitations.
- Space check: `powercfg /a` reports hibernation is already disabled and Fast Startup unavailable; `C:\hiberfil.sys` is absent. C: has 20.01 GB free and D: has 2.14 GB free against the 2 GB reserve. The attempted command to disable hibernation again required administrator privileges, so no additional space was reclaimed.
- Moved the briefing card directly under the Overview banner. A fresh browser load now places the saved AI summary before portfolio metrics and the watchlist; verified the live page at that position.

# Automatic startup market briefing — October 20

- Folio now checks once per local day when Overview opens whether the saved Market & AI briefing is stale and whether newly imported, substantive news, macro, or policy excerpts are available. It waits if an analysis is already queued or running, and avoids rerunning more than once every four hours.
- Headline-only and repeated-title publisher entries do not qualify. If there is no new substantive evidence, Overview says so clearly and keeps the saved report visible; if qualifying evidence exists, Folio queues a fresh report and shows its preparation state.
- Verified the new endpoint through the live dashboard. It correctly did not create a new report because the 197 newer evidence records contained no qualifying substantive excerpts. The latest report remains the October 20, 1:02 PM local briefing, based on 11 of 24 items, with partial-review scope displayed.
- Validation: research and route tests passed (82); frontend suite passed (40); TypeScript and production build passed. Folio was restarted with the configured D: llama3.2:3b model and the endpoint is active.
- C: reports 19.99 GB free. Hibernation was already disabled, Fast Startup unavailable, and `hiberfil.sys` absent; no space was reclaimed by the attempted setting change. D: remains at 2.14 GB free against its 2 GB reserve. Live market prices still require provider credentials.

# Richer RSS and Atom news excerpts — October 20

- Folio now reads the richest text a connected RSS or Atom feed supplies, including RSS `content:encoded` and Atom `content` bodies, instead of selecting only the short description field. HTML is reduced to plain text, active script/style content is discarded, and saved excerpts are capped at 5,000 characters.
- This gives scroll-triggered, startup and manual analysis more context when an issuer or publisher includes it in the feed. Folio still does not fetch full article pages; headline-only feeds remain excluded from automatic analysis and coverage is not represented as complete.
- Validation: 126 tracking and research tests passed (one skipped); three focused RSS/Atom ingestion tests passed, including encoded full-text selection, HTML handling, and script removal.
- Restarted the existing Windows launcher with the configured Llama 3.2 3B model on D:. The local monitor health check is healthy, the model endpoint reports `llama3.2:3b`, all six currently enabled issuer feeds were checked successfully, and the refreshed dashboard is open. Other issuer feeds remain paused after earlier HTTP 403 responses. Provider credentials for live IEX prices and Massive daily data are still not configured.
- Verified the Windows sign-in task exists and is ready. The launcher removed a duplicate Startup-folder shortcut so only one automatic startup path remains; the monitor and D: model stayed healthy. Updated the Windows guide to match the verified Task Scheduler setup.

# Single-key Alpaca daily history — October 20

- Alpaca IEX credentials now also drive the paced historical daily-bar queue when no Massive key is configured. Completed IEX daily bars are saved with provider provenance, feed the existing charts and technical indicators, and stay separate from live IEX snapshots and minute bars. Massive remains optional for its end-of-day dataset and publisher news.
- Settings and the Overview source status explain that one free Alpaca key pair supplies live prices, intraday bars, and daily chart history, while IEX is one exchange rather than consolidated U.S. coverage. The daily chart now identifies the actual provider instead of always labeling history as Massive.
- Verification: Alpaca provider, credential API, and tracking suite passed (58 tests, one skipped); frontend tests passed (40); TypeScript and production build passed. The full monitor module also ran but two PDF-specific cases could not import `pypdf` in this system Python environment.
- Official Alpaca documentation confirms historical bars accept `timeframe=1Day` and `feed=iex`, and its Basic plan supplies real-time IEX equities data. The feature is implemented and needs an Alpaca key pair in Settings before actual account data can be verified.
- Restarted the local monitor on the updated backend and reloaded the browser build. The health endpoint is healthy, `llama3.2:3b` is ready from the configured D: file, and the Overview correctly still marks prices as needing setup because no provider credentials are saved.

# Official BLS economic calendar — October 20

- Folio now reads the BLS-published iCalendar subscription instead of treating the calendar as a permanently paused RSS/page source. Upcoming timed releases honor the ICS timezone (with Eastern as the BLS schedule default); all-day events stay date-only and receive date-only macro reminders.
- BLS dates enter the Events calendar and the existing global macro rule, with source links retained. Expired synced all-day entries are removed with the rest of the calendar feed.
- Validation: timed/date-only parsing, folded descriptions, event storage, source health, and alert scheduling are covered by focused tests. The official BLS schedule documents the subscription URL. This shell cannot make live requests to the feed, so first-check runtime health remains to be confirmed after a normal Folio restart.
- Oct 20 live follow-up: the running monitor can reach the network and restored 65/65 SEC issuer mappings, all six enabled company feeds, and the BEA, Federal Reserve, and Bloom event calendars. A real local prompt completed through the configured Llama 3.2 3B endpoint. The BLS iCalendar and RSS endpoints both returned HTTP 403, so BLS release dates remain unavailable; Folio now records a specific source-health message and the alert form/guide state this gap clearly. Prices still require an Alpaca or Massive data key. Hibernate was already disabled and Fast Startup was unavailable, so those settings freed no additional disk space.
- Oct 20 source-health follow-up: the live API confirms the saved local model and automatic analysis are enabled, the SEC reports 65 verified issuers with zero unavailable, and six issuer feeds are healthy. The running service still returns its generic BLS error text until restart; Settings now translates that exact known response into the verified HTTP 403 explanation. Frontend suite passes (42) and production build passes; the focused BLS error test passes.

# Broadcom issuer event calendar — October 20

- Added Broadcom's official RSS Event Calendar as a scheduled company-calendar source. The parser extracts explicit date, time, and U.S. Eastern zone from event titles, labels earnings calls separately from other events, and keeps the original issuer URL on each calendar item. Synced entries participate in the existing earnings/company reminders and local AI event-preparation queue.
- Empty future schedules count as successful source checks and clear expired synced entries. The feed was inspected in the browser; its latest listed event is September 8, 2026, so it currently has no upcoming dates to show.
- Validation: four focused parser, reminder, and calendar-poll tests pass; Python bytecode compilation passes. Broad calendar API tests that bind local sockets could not run in this sandbox (Windows denied socket access), so they remain unverified here.
- The code is saved but requires the Folio monitor to load the updated backend before the new source appears in Settings/Source health. The current shell cannot inspect the running local service port; do not report the source as live until its source-health row appears after a normal Folio restart.

# AMD investor events calendar — October 20

- Added AMD's official investor-relations upcoming-events page as a scheduled calendar source. Folio discovers only same-host AMD `Add to Calendar` links, parses the issuer's iCalendar times and time zones, and keeps the event's official URL where supplied.
- The calendar poller avoids duplicate same-day AMD events already confirmed from another source and reports an empty future schedule as a healthy check.
- Current official page lists AMD Fiscal Third Quarter 2026 Financial Results on November 3, 2026 at 2:00 PM PDT, plus two December investor conferences. The feature is implemented in the saved backend; the running monitor must restart before the new `calendar:amd` source appears and begins polling.
- Added tests for AMD-host-only event links, timed and date-only iCalendar records, and calendar persistence. Python bytecode compilation passed; the relevant tracking and database suites passed 96 tests with one platform skip, and all four focused AMD calendar checks passed after adding the collector-level regression. API tests that bind local sockets remain restricted in this shell.
- Rechecked Windows storage and power state: C: has 19.90 GiB free, D: has 2.14 GiB free against its 2 GiB reserve, hibernation is already disabled, Fast Startup is unavailable, and `C:\hiberfil.sys` is absent. No additional storage was reclaimed by toggling these settings.

# Cross-feed article analysis reuse — October 29

- Automatic story review now fingerprints a source using its normalized HTTPS URL and exact excerpt. Tracking query parameters and fragments are ignored; distinct excerpts stay separate. Company-story analysis is queued before the broader market batch, and both scrolling views reuse an existing review for the same source text.
- The News and Market Themes views now link a saved analysis across feed record IDs. When a previously queued duplicate reaches the local AI worker after an equivalent review is already ready, Folio copies the validated result with a note that the model did not run a second time. Existing job history remains preserved.
- Verified the observed Hillsboro article across the live database: its `feed:` and `rss:` records produce the same source key, and the ready company-story review is selected over the queued market copy. The older queued entry has not been removed. The worker has not yet reached that entry, so its result-reuse behavior is implemented but not yet observed on that historical job.
- Python syntax compilation and the production TypeScript/Vite build passed. Restarted the Folio monitor (health check OK) while leaving the already-loaded `llama3.2:3b` process running; the D: volume later proved disconnected. Opened the dashboard in the browser. The private pre-restart database backup is `data/folio-before-article-dedupe-20261029.sqlite3`.
- Prices and price-derived technical/move analysis still await the Alpaca setup you deferred. The local model and saved-news analysis remain active.

# Analysis desk: News Pulse and current-session movers — October 29

- Added **News Pulse** as the default subview inside Analysis. It combines saved company and publisher evidence, deduplicates identical URL/excerpt records, compares 24-hour/7-day/30-day feed activity with the prior equal window, filters verified tracked tickers, shows topic activity and linked-company counts, and exposes source-linked local AI summaries.
- News Pulse keeps the existing scroll-to-analyze behavior and adds manual source review for publisher evidence. Automatic and manual review use separate endpoints so turning off automatic analysis does not disable a user-requested review. Headline-only evidence stays in the timeline but is excluded from automatic analysis. Market activity counts are labeled as feed coverage, not sentiment or price impact.
- Added **Why are tracked stocks moving today?** above Daily Moves. It ranks current-session verified tracked instruments by their IEX snapshot versus the prior close and attaches Folio's source-grounded AI move brief for 5%+ moves. It displays gainers and decliners separately and states that timing does not prove cause. When no current price feed is connected, it offers a direct link to Settings instead of estimating a move.
- The local date follows Folio's selected timezone. The current host has no configured Alpaca connection, so today's mover list will remain in its clearly labeled setup state until the user connects prices.
- Production TypeScript/Vite build passed. Restarted the Folio monitor; its health check is OK. No automated test suite was run for this feature pass, per the updated priority to spend more time on Analysis features.

# Keep an already-loaded model available when D: disconnects — October 29

- The external D: volume was absent during the first check. Although `llama3.2:3b` had already been loaded from the configured file, Folio initially showed it paused because the runtime required the file path to remain mounted on every health check.
- Updated Windows model recovery so an already-loaded configured model that is still answering remains usable when D: is temporarily disconnected. Folio does not start another server without the model file; after a computer or model-server restart, D: must be mounted again.
- Verification: the model API returned an actual local response, the monitor health endpoint is healthy, the local-AI source reports ready, its pause notice was removed, and a queued MSFT SEC-facts analysis completed while D: was disconnected. The refreshed dashboard no longer reports AI paused.
- D: is now reconnected and the configured model file is present. Folio must be able to read D: before restarting Windows or the model server so it can reload the weights. Price data is still unconfigured, so the new mover panel waits for the Alpaca connection you deferred.

# Analysis desk: earnings and SEC releases — October 29

- Added an **Earnings & releases** view inside Analysis. It combines confirmed upcoming company and earnings dates (30/60/90-day window) with recent SEC quarterly/annual reports and 8-K items that identify financial results.
- Upcoming events link to the original issuer source and show Folio's existing AI preparation plus reported SEC quarter facts when available. Recent filings link to EDGAR, reuse existing source analysis, and allow a user-requested local review of the original saved filing excerpt. AI output keeps source quotations, uncertainty, and inference scope visible; failed jobs can be retried.
- The existing full event calendar and Upcoming events view remain available. Unsupported or unconfirmed events are not invented. SEC filing metadata is distinguished from full filing content.
- Production TypeScript/Vite build passed after adding the new view and responsive layout. No automated test suite was run for this feature pass, consistent with the current preference to prioritize Analysis work.
- Prices and price-derived technical analysis still require the Alpaca setup that was deferred. D: is reconnected, the configured model endpoint answers as `llama3.2:3b`, and the Folio health endpoint reports healthy. The Windows sign-in startup setup was skipped in this launch.

# Analysis desk: completed-session mover fallback — October 29

- Updated the Daily moves summary to use verified tracked-name daily bars when no current-session IEX quotes are available. It ranks the latest shared completed session, clearly labels the date and delayed-data state, and continues to prefer live IEX when current quotes exist.
- Daily bars older than four calendar days are excluded. The panel links the existing 5%+ local AI move review for the matching symbol/session and keeps causal claims labeled as uncertain.
- Rebuilt successfully with TypeScript/Vite. No test suite was run for this feature pass.
- Startup check: the Windows Task Scheduler API is inaccessible in this session, but the saved task file confirms an existing per-user logon task already points to the current Folio launcher. No duplicate task was added. The existing task's next real sign-in run remains the final runtime check for automatic startup.
- Runtime follow-up: the local model endpoint answered as `llama3.2:3b`; Folio's health endpoint returned healthy; the dashboard refreshed successfully. The refreshed overview showed SEC fresh and all seven enabled issuer feeds fresh. Alpaca IEX and daily price history remain unconfigured.

# Earnings desk: request an event brief before the automatic window — October 29

- Added a **Prepare AI brief now** action for source-confirmed earnings and company events in the next 90 days. Automatic briefs still queue near the event; the user can now request the same source-grounded pre-event analysis earlier.
- Manual briefs reuse SEC-reported comparable quarter facts and up to 45 days of saved company evidence, deduplicate against the event's existing job, move requested work forward in the local queue, and keep the original date/source, uncertainties, and no-forecast limits visible.
- Production TypeScript/Vite build and backend syntax compilation passed. No automated test suite was run for this feature pass.
- Restarted the Folio monitor so the new action is active; the D: model server was left running. The health endpoint returned healthy and the updated dashboard opened. Source polling was still underway immediately after restart; live IEX and daily-price providers still need account keys.






















# Calendar collector diagnostics and refresh — October 28

- The shared calendar failures were direct DNS lookup errors that had been reduced to a generic “Source unavailable” message. Folio now identifies DNS failures, and HTTP 403 pages clearly state that the source denied automated polling.
- The one-click source refresh now triggers the Treasury yield-curve refresh as well as SEC, news, and calendar checks.
- Rechecked official calendars from Folio’s collector: BEA (51 dates), FOMC (10 dates), AMD (3 events), Microsoft (1 event), and Treasury yields succeeded. Microsoft’s official investor page changed from a labeled “Upcoming” item to its current FY27 Q1 title; the parser now handles that published-date format and keeps the event time unspecified.
- BLS, Bloom Energy, Broadcom, and NVIDIA event calendars returned HTTP 403 to automated polling; Folio now reports the access block instead of a generic outage. Their official links remain the best source for updates until access changes.
- Backend syntax compilation passed, and Folio’s local health endpoint returned healthy after launch. No automated suite was run.

# Palantir earnings calendar coverage — October 28

- Added Palantir Investor Relations Events as a source-backed calendar collector. It imports upcoming earnings and company dates only, keeps date-only events free of inferred times, and preserves original source links.
- The official page returned one confirmed upcoming event: PLTR Q3 2026 earnings on November 2, 2026. Folio stored it in the live calendar, marked the source healthy, and automatically queued the existing local pre-event AI brief.
- Python syntax compilation passed. The AI brief is queued for the configured local model and remains subject to its availability.

# Palantir confirmed-event coverage — October 28

- Added a date-only parser for Palantir's official Investor Relations Events page and registered it in the six-hour calendar collector. It imports only dated event entries, preserves the official source link, and never invents an event time.
- Folio refreshed the source successfully and imported PLTR Q3 2026 earnings for November 2. Its existing automatic pre-event analysis queued a brief for the configured local model.
- Python syntax compilation passed. The queued AI brief is awaiting completion by the local worker.


# Market coverage windows and Analysis deep links — October 28

- Market Themes now switches between 24-hour, 7-day, and 30-day saved-source windows and compares linked-item counts with the immediately preceding window. Counts remain explicitly labeled as feed activity, not sentiment, importance, confirmation, or price impact. The one-click market brief still states that it analyzes the past day.
- Folio accepts direct Analysis links using ?view=analysis&tab=themes (plus news, daily moves, earnings, and events) so the market desk can open on the desired analysis without changing the normal overview default.
- Updated the local-AI system prompt to preserve issuer/regulator/publisher attribution and avoid describing known official sources as having unknown credibility. It continues to distinguish source assertions from independent verification.
- Production TypeScript/Vite build completed and the updated browser dashboard rendered Market Themes with the time-range controls. Backend AI prompt syntax compiled successfully.

# Market Themes scope filters — October 28

- Added scope controls for all coverage, explicit verified tracked-name mentions, or broader items without a tracked-ticker match. Each scope keeps the 24-hour/7-day/30-day window and prior-period comparison.
- Added clear scope notes: tracked links indicate explicit article mentions, while a broad item without a ticker match may still affect several companies. The full-market one-click AI brief remains separate from the display filter.
- Production TypeScript/Vite build passed; the refreshed Analysis URL opens the Market Themes view. No automated suite was run.

# AI-ready market coverage filter — October 28

- Added a toggle to scope Market Themes to recent source items that have substantive excerpts and a connected feed, using Folio’s existing AI-review eligibility checks. The toggle composes with the time range and tracked/broad coverage filters.
- Clarified that eligibility does not mean an analysis has completed and that the model may return no supported explanation.
- Production TypeScript/Vite build passed. No automated suite was run.

# Watchlist group breadth in Daily Moves — October 28

- Added a group-level breadth panel above individual gainers and decliners. It summarizes the available same-session or latest daily price set by the user's watchlist groups, showing an equal-weight average, advancing/declining count, and priced sample size.
- Kept the calculation limited to verified, actively watched instruments already in the mover set. The display notes that groups can overlap, missing prices are excluded, and the average is not an index or proof of exposure.
- Production TypeScript/Vite build passed. Folio currently has no connected price source, so live group values will appear only after a supported price connection supplies quotes. No automated suite was run.

# News Pulse source-scope filters — October 28

- Added source-scope filtering for all saved evidence, company stories, or market and macro sources, composable with date range, company, and text search.
- Fixed News Pulse activity totals and prior-period comparison so they use the current filters rather than silently counting all items. Tracked-company link and AI-ready counts remain tied to the visible filtered set.
- Production TypeScript/Vite build passed. No automated suite was run.

# Remembered startup workspace — October 28

- Folio now opens on the last-used workspace page, with Analysis as the first-run default. Explicit `?view=` links override the remembered page.
- Analysis remembers the last selected subtab on this device. Explicit `?tab=` links override that preference. The saved page/tab are local UI preferences only; storage failure leaves the app usable.
- Production TypeScript/Vite build passed. No automated suite was run.

# IEX snapshot freshness labeling — October 28

- Daily price ingestion now compares Alpaca's latest-trade timestamp with its latest minute-bar timestamp and stores whichever observation is newer, so an idle last trade does not hide a fresher minute close.
- Market Pulse now uses a 15-minute freshness window consistent with Folio's live-price alert logic. Fresh one-exchange snapshots are labeled with their count and local-time timestamp; older IEX readings are labeled as saved prints, and daily dates are normalized before display.
- Production TypeScript/Vite build and Python syntax compilation for the changed provider passed. No automated suite was run.

# Daily Moves universe filters — October 28

- Daily Moves now filters movers by watchlist group, minimum absolute move (any, 2%, or 5%), and ticker/company text. It can show the top five leaders or all matching gainers and decliners, with counts for priced names and matches.
- Filters apply to the observed same-session price set; AI explanations remain attached to qualifying move records, and zero-change names are excluded from the movers count.
- Production TypeScript/Vite build passed. No automated suite was run.

# Key developments alert view — October 28

- Added a focused Alerts inbox view for tagged issuer developments, earnings and macro reminders, major SEC filings (8-K/10-Q/10-K/6-K/20-F and 13D/G), 5%+ daily moves, and selected long-term technical breaks.
- New installs default to the focused view. Existing saved filter choices are preserved, and All alerts remains available for the full inbox. The view documents its matching categories and does not mark anything read automatically.
- Production TypeScript/Vite build passed. No automated suite was run.

# Technical context for price-move analysis — October 28

- Automatic AI reviews for qualifying 5%+ moves now receive Folio-calculated RSI, MACD, moving averages, multi-session returns, range position, volume ratio, volatility, ATR, and drawdown as a separate evidence item. Intraday reviews recompute a provisional technical backdrop with the latest IEX snapshot; completed-session reviews use saved daily bars.
- Daily Moves surfaces available technical readings beneath each mover, with the stored-history date and a note that daily indicators can lag a live quote. Model instructions keep technical context separate from news and do not treat either timing or indicators as proof of cause or as a forecast.
- Production TypeScript/Vite build passed; backend syntax compilation passed; monitor health endpoint returned healthy after restart. The Daily Moves view opened in Folio. No price feed is connected, so actual mover cards and indicator values cannot yet be populated; no automated suite was run.

# Focused Analysis workspace — October 28

- Collapsed the 81-company technical readings table behind a clear, accessible disclosure in Analysis. This keeps Daily Moves, News Pulse, and event research in focus while leaving the full technical table and company detail actions one click away.
- Production TypeScript/Vite build passed. No automated suite was run.

# Major dates calendar filter — October 28

- Added a saved “Major dates only” calendar switch. It prioritizes earnings and FOMC dates, selected high-impact economic release titles, and company-event titles naming larger milestones such as results, guidance, acquisitions, contracts, or clinical/FDA updates.
- Kept category toggles, company/group scope, market-date visibility, and calendar export composable with the new filter. The UI explains that the title-based shortcut does not establish regulatory materiality.
- Production TypeScript/Vite build passed. No automated suite was run.

# Visible AI takeaways in News Pulse — October 28

- Completed single-story local AI reviews now surface their first supported implication as a compact “Quick take” on the story card. The detailed facts and remaining uncertainties stay expandable beneath it.
- Added direct evidence links alongside quoted facts and AI inferences when the saved evidence has an HTTPS source URL. Unsourced generated text is not given a fabricated citation.
- Production TypeScript/Vite build passed. The News Pulse was opened in Folio; no new analysis was generated for verification. No automated suite was run.

# Priority scan for News Pulse — October 28

- Added a saved Priority scan order that ranks exact verified tracked-company links, explicit event or market-catalyst wording, recent publication time, and substantive excerpts. Newest-first remains selectable.
- Each card shows the visible basis for its priority label, and the page explains that ranking is a reading aid rather than a measure of importance, sentiment, or price impact.
- Production TypeScript/Vite build passed. No automated suite was run.

# SEC reported-period comparisons — October 28

- Financial summary cards now calculate nearby quarter-over-quarter and year-over-year changes from the same SEC metric and unit. Annual mode shows the prior-year comparison. Percentage changes appear only when the earlier value is positive; otherwise the card shows an absolute change.
- The financials note explains the matching windows and comparison limits. Missing or unsupported comparisons remain blank rather than being inferred.
- Production TypeScript/Vite build passed. No automated suite was run.

# On-demand daily-move research — October 29

- Daily Moves now offers a per-company “Analyze this move” action for any nonzero observed move, including moves below the automatic 5% threshold. It reuses the same saved price, technical, company-news, filing, and broad-market evidence path as automatic significant-move reviews.
- The request requires local AI and a fresh live quote or recent daily price history for a verified tracked company; unavailable data stays a clear blocker. Existing automatic 5% reviews are unchanged.
- Production TypeScript/Vite build and backend syntax compilation passed. No automated suite was run.

# Movement context and source refresh coordination — October 29

- Daily move reviews now include nearby earnings-calendar evidence. The local AI must identify a scheduled date as a schedule announcement and cannot describe it as completed results, guidance, or a proven catalyst.
- Manual refresh requests now coordinate with active SEC, calendar, Treasury and feed polling. A refresh arriving during a live source cycle no longer resets the cycle timers and causes duplicate feed requests.
- Folio’s configured Llama 3.2 3B GGUF is present at the saved D: path with the configured size. C: has 14.9 GB free; D: has 2.1 GB free, just above the configured reserve.
- Python syntax compilation passed. The active monitor was not restarted in this environment, so the refresh coordination change takes effect on its next start. No automated suite was run.

# Analysis startup default — October 28

- Fresh profiles now open the Analysis desk on Daily moves, so the first screen surfaces tracked-company movement context. A saved analysis tab or explicit URL tab still takes precedence.
- Production TypeScript/Vite build passed. Existing large JavaScript chunk warning remains; no automated suite was run.

# Daily-move performance horizons — October 28

- Daily mover cards now show 1-week, 1-month, 3-month, and year-to-date price returns from Folio's saved daily bars, with an expandable sparkline. Periods use trading sessions (5, 21, and 63 observations) and report their latest stored date and provider; returns exclude dividends.
- Visible mover cards request their saved histories automatically from Folio's local endpoint; provider polling is unchanged. If there are fewer than two usable bars, the panel explains that a price connection and stored history are needed.
- Follow-up reduces opening friction further: saved daily history now loads as each visible mover appears, and available return horizons are immediately visible while the chart stays expandable. Production TypeScript/Vite build passed. The live dashboard shows Local AI ready and Analysis → Daily moves, but no price provider is connected, so mover cards and saved-history results cannot be demonstrated with this account yet. No automated suite was run.

# Focused Analysis workspace — October 28

- The market-wide Market Pulse panel now appears only in Technicals. Analysis opens directly onto its dedicated workspace instead of making the user scroll past a large duplicate market overview.
- Rebuilt and refreshed the live Folio tab. The accessibility view confirms the Analysis banner and research tabs appear before Daily Moves, with Local AI ready; the rendered view shows the intended focused layout. Daily prices remain disconnected, as the dashboard reports.

# Recent source context without prices — October 28

- When the mover set is unavailable, Daily Moves now shows up to five recent, substantive saved excerpts from verified tracked companies and market evidence, with source links, timestamps, existing AI results, and manual review actions.
- With local AI and automatic news analysis enabled, fresh eligible cards use Folio's existing in-view queue after remaining visible for 900 ms. Company excerpts are restricted to verified watched names and the prior 48 hours; market evidence follows the existing source-quality and freshness gate. Source proximity is explicitly not presented as proof of a price cause.
- Production build passed. The refreshed Folio dashboard rendered real saved evidence in the fallback panel, showed Local AI ready and “Scroll-to-review on,” and retained the clear price-data setup state. Existing JavaScript bundle-size warning remains; no automated suite was run.
- Follow-up makes each ready review compact: a one-line AI takeaway and citation are visible by default, while detailed source facts and uncertainty open on demand. The evidence-missing/limited-analysis warning remains visible before its full review is expanded. The refreshed dashboard confirms this compact layout with real NVIDIA, Meta, Microsoft, and market-source items.

# Compact evidence and source retry status — October 29

- Recent evidence cards now keep long source excerpts behind a short preview with a “Read source excerpt” control; source, timestamp, cited AI takeaway, and review status remain visible.
- Source health now labels transient failures as “Retrying” when a recent successful SEC, company-feed, or daily-data check is still within Folio’s freshness window. The last successful check remains visible, and stale retries still show as errors.
- Production TypeScript/Vite build passed. Existing large JavaScript chunk warning remains; no automated suite was run.

# Earnings and event AI takeaways — October 29

- Prepared earnings and company-event reviews now show a one-line source-linked AI inference (or an explicitly labeled quoted source fact) in the event list, together with the saved-evidence scope note. Original source facts, full reasoning and uncertainties remain expandable.
- Production TypeScript/Vite build passed. Existing large JavaScript chunk warning remains; no automated suite was run.
- Visual follow-up corrected the Earnings & releases cards to Folio’s light sage palette, with readable headings, body copy, source links, controls, and contrast on summary panels. Production build passed again after the visual update; no automated suite was run.

# Windows launcher opens Analysis — October 29

- The Windows desktop launcher now opens Analysis → Daily moves directly after it starts the local service. With no price provider, this is Folio’s saved news and AI-takeaway view; with prices configured, it surfaces the mover analysis first.
- Updated the Windows setup guide with the new default. PowerShell parser accepted the launcher script; no automated suite or installer build was run.

# Local AI failure messages — October 29

- Added shared user-facing copy for rejected or incomplete local analyses across earnings, market themes, financial review, and saved research results. The message explains that no summary was saved and offers retry/source actions without incorrectly implying the worker is offline.
- Production TypeScript/Vite build passed. Folio Earnings & releases rendered the updated message for the saved MSFT, RDDT, and AMD failures, while Local AI still showed as ready. No automated suite was run.
- The backend now maps common model validation failures to safe, actionable reasons (unsupported quote/citation, invented number, repeated output, response format, or incomplete local request) and never stores raw generated text in the job error. Python syntax compilation and the production frontend build passed. Existing saved failures retain their original generic error; the improved backend reason appears on later reviews after the service loads this code.

# Market theme coverage shifts — October 29

- Analysis → Market themes now surfaces the largest changes in saved story counts by topic versus the adjacent prior window, using the existing 24-hour, 7-day, and 30-day filters and current search/scope.
- The card explicitly labels this as source activity, not price action, sentiment, importance, or a catalyst. It also warns that adding feeds or backfilled stories can shift counts; this matters because the current window contains much newer feed coverage than the prior window.
- Production build passed and the live Folio Market themes view rendered five coverage shifts against its existing linked stories and source summaries. No automated suite was run.

# AI source credibility guard — October 29

- Local AI validation now rejects unsupported statements that a named source's credibility or reliability is unknown, unless the supplied source itself makes that claim. Folio requests a corrected response before saving; generated claims about source trust are not treated as uncertainty by default.
- Added a precise saved-job error reason for this rejection. Python syntax compilation and a focused phrase-recognition check passed; no full test suite was run. The running monitor must load the updated backend before applying this rule, and existing saved summaries are preserved.

# November 16, 2026 — live service and refreshed UI verified

The existing local API returned healthy (`/api/health`: HTTP 200, version 0.3.0, network polling enabled). Read-only `/api/state` confirms 81 active confirmed instruments, 0/81 fresh intraday quotes, 0/81 saved daily bars, no Alpaca or Massive key, and IEX selected. SEC reported 65/65 mapped issuers checked in the prior 10 minutes. Google News RSS discovery was healthy; SearXNG and GDELT were in scheduled retry/backoff. The loaded local model is responding, but its configured weight file is unavailable on D:; keep the current monitor running and reconnect D: before restarting the model server.

The older live Settings page offered IEX and delayed Alpaca SIP; Massive was listed only for end-of-day history and headlines. The source now includes Massive 15-minute-delayed snapshots. To avoid front/backend mismatch, the API advertises supported price feeds, and the refreshed UI shows only advertised feeds (with a safe IEX/delayed-SIP fallback for older servers). It also shows the loaded-model/D: warning on every page. The frontend build passed (1,676 modules), and six backend modules passed Python AST parsing. The rebuilt page rendered the drive warning against the existing live API. No keys were entered, provider quote request was made, database changed, or backend restarted.

The live service identity and database path are still unknown. Task Manager exposes only a higher-integrity window to the desktop helper; command-line process and TCP-owner inspection remain unavailable. Do not replace or restart the existing service until its PID, command line, and actual database path are confirmed and that database is backed up. D: was not mounted in this environment. No tests were run; no external code or packages were copied or installed in this update.

# November 8, 2026, 10:26 PM ET — analysis restatement guard added; safe runtime adoption pending
# Source reader polish and guarded Windows launch — November 19, 2026

- Reworked Analysis → Source reader into a balanced capture/library view with a visible character count, saved-source count, clearer review states, and status filters that now filter the sections shown inside each source card. Added responsive layout styling; the saved-source and retry actions remain available.
- TypeScript project compilation and the production Vite build passed (1,691 modules). The initial `pnpm build` wrapper was blocked by a Windows `EPERM` realpath failure; direct TypeScript and Vite invocations completed successfully. No tests were run.
- D: is mounted; the configured Llama 3.2 3B file exists at its configured folder, and after the private backup C:/D: have about 1.98/2.14 GiB free. The saved D: reserve is 1 GiB. The guarded model-only launcher found 1.2 GiB available RAM, below the 5 GiB load threshold, and safely left the model stopped.
- Created a private SQLite online backup at `data/folio-before-source-reader-activation-20261119.sqlite3`; its `PRAGMA quick_check` returned `ok`.
- The guarded Windows launcher refused to start a second monitor because port 8766 is occupied by an unknown process that does not answer Folio health checks. Windows also blocked read-only listener identification. No service was stopped, database was changed, or startup task was added. The new UI build is therefore not yet active in the existing app. Desktop installers were not built: this Windows workspace has no Rust/Cargo toolchain, and a macOS builder is unavailable here.

# User-rated background article reading — November 19, 2026

- Search leads marked **Useful** can now enter the existing public-page reader automatically when the setting in Reports → AI & connections is on (default on). It reads one page every 15 minutes, up to six per rolling 24 hours; it honors robots.txt, publisher delays, public HTTPS/DNS checks, paywall checks and the existing request/response limits. It does not convert leads into News items or alerts. If local AI and automatic news analysis are enabled, readable text can enter the existing bounded local review queue.
- The discovery lead cards now show queued/reading/available/blocked/unavailable states. Turning the setting off cancels queued reads; turning it back on requeues recent Useful leads. Manually loaded Useful leads update their card state too.
- TypeScript project compilation, the production Vite build (1,692 modules), and Python AST parsing for the three changed backend modules passed. No test suite was run. No external package or code was added.
- This remains source-only. The configured app port 8766 is occupied by a process that failed Folio health checks and could not be identified; do not start another monitor. Windows Rust/Cargo and a macOS build host are not available here, so the NSIS installer and Mac app/DMG could not be rebuilt. The existing Mac source launcher stores new Mac data under `~/Library/Application Support/Folio` and does not depend on D:; the Windows source launcher continues to use the configured D: model with disk and memory guards.

# News source-health controls — November 19, 2026

- Adapted the side build's source search/status-filter pattern into News Pulse. The detailed source list can now find by label, ticker/source ID, or latest status message; it filters All, Needs attention, or Recent and expands beyond the first eight matches. Paused company and topic feeds are included so they can be located without opening a second status screen.
- Clarified that source status is a check record, not a measure of news volume, and linked paused company/topic feeds to their respective settings pages. The existing **Check sources** action still requests a whole monitor refresh; this change does not add targeted retry behavior or bypass publisher backoff.
- Corrected the usable-state guide to distinguish source code from the unverified live service. `tsc -b` passed and Vite production build passed (1,693 modules); no tests were run. The final port check received no response on 8766 or the other expected service ports; no service or database was started or changed. The source update is not confirmed active in the open dashboard. Cargo/Rust are unavailable, so a Windows Tauri installer cannot be built here; macOS packaging requires a Mac host.
- Provenance: behavior was adapted from the user-provided side checkout's `HeadlineFeedHealth` interface. No public external code, package, endpoint, or third-party service was used.
- Final read-only status: D: is mounted with 2.14 GiB free; C: has 1.23 GiB free, 0.23 GiB above the 1 GiB floor. Expected ports 8766, 4173, 8765, 8080, 1234, 1235, and 6333 did not respond. An ephemeral loopback bind succeeded but 8766 could not be bound; `netstat` showed no row and Windows denied the CIM owner query, so the port owner is unresolved. No service, database, model, or existing listener was changed.

# News-discovery stack review — November 19, 2026

- Confirmed the current Folio source already schedules SearXNG, GDELT, and Google News RSS as separate background discovery providers on 15-minute intervals. Their query cursors and failure/backoff state are independently persisted and staggered across the shared watchlist/theme rotation. Search results remain unverified leads; no page fetch, news item, alert, or AI review is created by these background searches.
- TinyFish reviewed official deployment docs for additional collectors. RSS-Bridge requires PHP 7.4+; no `php.exe` is available in PATH. RSSHub's recommended Docker Compose deployment includes a Browserless/Chromium sidecar and configures Redis; the existing Docker-backed services are offline. Scrapy 2.20 supports Python 3.11+ and 64-bit Windows wheels for compiled dependencies, but Scrapy is not installed in Folio's Python 3.11.9 environment.
- No collector or package was installed. C: has 1.23 GiB free and D: 2.14 GiB; the remaining disk headroom is too small to justify adding runtimes before a documented coverage gap and storage budget are established. Next, restore the existing D: services and verify provider health; pilot RSS-Bridge or a narrowly scoped Scrapy crawler only for a measured source gap.
- Official sources: [RSS-Bridge requirements](https://rss-bridge.github.io/rss-bridge/General/Requirements.html), [RSSHub deployment](https://docs.rsshub.app/deploy/), and [Scrapy 2.20 installation guidance](https://docs.scrapy.org/en/latest/intro/install.html). TinyFish queries used only tool/project names and deployment questions; no private Folio data was sent. No third-party code or package was copied or installed.

# Market data overview streamlined — November 19, 2026

- Simplified the Settings → Market data status card into a clear connection state, four coverage counts (fresh, older, missing, and daily history), and an optional provider explanation. When prices are not configured, it says news and filings still work and jumps directly to the existing price setup form.
- Kept all feed selection, key entry, provider labels, timestamps, source health, coverage calculations, and no-order behavior unchanged. No provider request, credential, database or monitor state was changed.
- Read the existing market-data coverage tests and their fixture expectations before editing; no tests were added or run. TypeScript no-emit compilation passed and Vite production build passed (1,694 modules). Current C:/D: free space is about 1.09/1.23 GiB.
- Live-state correction: the monitor database is actively updating despite shell HTTP requests not reaching its local service. Do not start a second monitor or replace the unknown listener. The latest database lacked the saved-lead reader table, so that backend addition is not active there.

# Folio backup space recovery — November 19, 2026

- The `data` folder contained 76 timestamped SQLite backups totaling about 2.5 GiB. The active DB stayed about 70 MiB; its write-ahead log was empty. The disk free space had fallen to about 220 MiB, below the user's 1 GiB floor.
- Copied the 46 oldest snapshots (929.5 MiB total) into `D:\research_data_lake\FolioBackups`. Each archived copy was size-checked and SHA-256 compared with its original. A manifest records every filename, size, timestamp, and hash. Only after all 46 comparisons passed were those original backup copies removed from C:.
- The live `data/folio.sqlite3` and 30 newest backups remain in the Folio project. The archive leaves C: with about 1.09 GiB free and D: with about 1.23 GiB free, above both 1 GiB reserves. Future disk-heavy builds should wait for more headroom.

# Market data setup streamlined — November 19, 2026

- Kept the free Alpaca IEX route and key-entry form prominent; moved the optional Massive data connection behind a disclosure. The disclosure opens automatically when a Massive key is configured or Massive delayed snapshots are selected.
- Bumped the public-shell cache from `folio-shell-v5` to `folio-shell-v6` so a service-worker update can replace cached app assets after the new build is loaded.
- TypeScript no-emit compilation and Vite production build passed (1,694 modules). No tests were added or run. No new dependency, external code, or provider endpoint was added. The screen still cannot be visually confirmed against the running app because its local service is inaccessible from the shell.
- Read the side handoff's coverage components and tests before deciding on parity. Main News Pulse already provides archive-wide per-company activity and connector gaps; the side coverage board would duplicate that flow. Main Market themes also covers broad topic updates, so no duplicate views were added.
- Latest byte-level disk check: C: about 1.09 GiB free (91 MiB above the 1 GiB floor); D: about 1.10 GiB free (101 MiB above). Avoid builds, downloads, and container starts until more space is available.

# Runtime identity recheck — November 19, 2026

- The Folio window could not be inspected: the desktop automation helper failed while creating its kernel files. At that earlier check, local shell requests and process-owner inspection were unavailable, so the listener identity was unknown. A later direct check below confirmed healthy API and preview responses, but process-owner inspection is still denied.
- No monitor, model, database, or listener was started, stopped, or changed. Three older snapshots were moved to D: after SHA-256 verification. The Windows app-style launcher and Mac source launcher remain available in the source project; native installers still require the appropriate platform build tools. At that earlier check, C: had 1.21 GiB and D: 1.13 GiB free; the later disk reading is recorded below.

# Guarded local-AI launch recheck — November 19, 2026

- Replaced the model launcher’s connection-only port probe with an exclusive bind check. If the local endpoint cannot be identified and port 1235 is not bindable, it leaves analysis alone and does not start a duplicate llama.cpp server.
- PowerShell syntax parsing passed. A real model-only launch attempt was safely refused because port 1235 could not be bound; a direct listener-table query was denied by Windows, and the shell returned no process-owner result. The D: model file exists at the configured path and matches the recorded 2,019,377,696-byte size. The later live check below confirmed the model is already serving.
- Read the relevant `test_local_runtime.py` expectations before editing. No tests were added or run. The guarded launch did not start a model, monitor, or database process.

# Live runtime and AI analysis verified — November 19, 2026

- After enabling the requested local network access, `http://127.0.0.1:8766/api/health` returned healthy version 0.3.0. The preview at `http://127.0.0.1:4173/` returned HTTP 200; its JavaScript asset exactly matched the current `dist` bundle.
- Authenticated local `/api/state` reported 86 instruments (81 verified/watchlisted, 3 unverified, 2 sold), IEX selected, zero saved quotes, and no Alpaca or Massive credentials. Local AI reported ready, and `http://127.0.0.1:1235/v1/models` returned `llama3.2:3b`.
- A read-only database check returned `quick_check: ok`, 790 completed analysis jobs and 26 errors, and no `web_discovery_article_reads` table. The newest completed job used `llama3.2:3b`, had one evidence item, one fact linked to that evidence, one reasoning point, and a scope note.
- The model launcher’s exclusive bind guard refused to create a duplicate; the existing model endpoint verified the model was already serving. Windows still denied process-owner inspection, so no service restart was attempted. The current page could not be visually inspected because the desktop helper failed to initialize.
- One normal source refresh was accepted by the live monitor. The Federal Reserve source remained in scheduled backoff; fetching its public RSS through Folio’s own `fetch` function succeeded and parsed 20 items with ETag/Last-Modified. The source URL is listed on the [Federal Reserve RSS page](https://www.federalreserve.gov/feeds/feeds.htm); its next saved retry is 2026-11-20 06:52 UTC. No private data was sent to TinyFish.
- Current discovery status: SearXNG and Google News RSS succeeded; GDELT remains in backoff, and broad Google News research feeds remain paused after HTTP 429. Their saved retry behavior was preserved.
- A fresh read-only queue summary found 790 ready and 26 error jobs: 10 `ValueError`, 3 JSON-format failures, 1 quote/citation mismatch, 7 evidence/safety validation failures, 2 unavailable local reviews, 2 withheld advice claims, and 1 unsupported source-credibility claim. No jobs were retried or changed.

# One AI review recovered and D: service health — November 19, 2026

- Read `tests/test_research.py::test_retry_puts_failed_job_at_front_of_queue` before using the existing per-job retry route. Inspected one `LRCX filed 10-Q` failure: one saved 8,000-character SEC EDGAR excerpt, partial-review scope note, no prior result, and a recorded JSONDecodeError. A fresh online backup `data/folio-before-single-lrcx-retry-20261119-2152.sqlite3` passed `quick_check` (70,967,296 bytes; SHA-256 `BE425F1DDB433D29F064257513A6AC588BB7C25B7DE355B91F8C263A4DCD4C7A`).
- Verified the exact failed job through Folio's local-only session API and submitted one retry. The temporary session was revoked. The job completed `ready` with two facts, two reasoning points and one uncertainty; both citations resolve to the saved SEC evidence, and both quotes match under Folio's whitespace normalization. The partial-review scope note is present. Queue now has 792 ready and 25 errors; no other job was retried.
- Existing D: services answered their health checks: SearXNG HTTP 200; Qdrant HTTP 200, collection `folio_news_v1` green with 139 points; LM Studio returned its Nomic embedding model and local instruction models; Redis port 6379 accepted TCP. SearXNG and Google News RSS each refreshed eight candidate leads. GDELT's scheduled request timed out after ten failures and remains in backoff until 2026-11-20 06:51 UTC (1:51 AM ET). Docker's Linux-engine pipe returned permission denied; no container or service was started.
- Archived the next-oldest C: snapshot, `folio-before-article-job-fix-20261109-150127.sqlite3`, to the existing D: archive after SHA-256 verification (`71EE07CC3FE5E0E4C6EEB19DA92EC4CB655AFDAE3271FEDB28B1B3B91ABCC637`) and manifest confirmation. The archive now has 50 snapshots totaling 1,115,381,760 bytes. The matching C: copy was removed only after verification. Latest free space is C: 1.09 GiB and D: 1.10 GiB, about 91/101 MiB above the 1 GiB floors.
- No code, packages, or new data source were added; no tests or builds were run. The automatic saved-link reader table remains absent, the monitor process owner remains unreadable, and the UI still could not be visually inspected. Keep the existing source pauses and avoid disk-heavy work.
# Live stack and storage recheck — November 19, 2026, 10:11 PM ET

- Read-only health checks returned HTTP 200 for Folio API 0.3.0 (8766), the preview (4173), `llama3.2:3b` (1235), SearXNG, and Qdrant. SQLite `quick_check` returned `ok`; the current queue has 792 ready and 25 error reviews. The active DB still lacks `web_discovery_article_reads`.
- The last authenticated app state showed 86 instruments, IEX selected, and no saved market-data credentials or quotes. SearXNG and Google News RSS last saved eight candidate leads each; GDELT timed out and remains in scheduled backoff. Broad Google News feeds remain paused after HTTP 429. No discovery refresh was forced.
- C: has 1.07 GiB free and D: 1.10 GiB, about 72/101 MiB above the 1 GiB floor. No build, package, download, backup transfer, service restart, test, or database write was made. Keep future activity small until there is more disk headroom.
- The Windows source launcher uses the configured model on D:. The Mac source launcher stores new local data under `~/Library/Application Support/Folio` and does not require D:. This checkout has no native Windows or Mac installer; Tauri has NSIS/app/DMG targets, but Cargo/Rust are not installed in this Windows environment.
- Visual inspection and process-owner identification remain unavailable. No package, provider, code, or endpoint was added in this check.
# Scheduled news-discovery and disk check — November 19, 2026, 10:18 PM ET

- Normal scheduled checks saved eight SearXNG and eight Google News RSS candidate links with zero failures; next polls are due at 10:32 PM ET. GDELT remains in saved backoff after ten failures, with its next attempt at 1:51 AM ET. No provider retry was forced.
- C: has 1.06 GiB free and D: 1.10 GiB, about 61/101 MiB above the 1 GiB floors. Avoid build, install, download, backup transfer, and container activity while headroom is this narrow.
# Disk reserve check — November 19, 2026, 10:21 PM ET

At 10:21 PM ET, C: measured 1.05 GiB free, about 51 MiB above the 1 GiB floor; D: measured 1.10 GiB free, about 101 MiB above. Avoid disk-heavy changes. No build, backup transfer, download, or service restart was attempted.

# Price setup UI, runtime, and storage — November 19, 2026, 10:44 PM ET

- Simplified Market data: the default view now shows connection state and a short next step; feed options, long pricing explanations, and key entry are collapsed under an accessible disclosure. Massive selection links to its separate key panel. Price saving/provider logic was preserved.
- Read existing credential test source before editing; there are no UI tests for this component. TypeScript project compilation passed. Vite production build succeeded (1,694 modules), and the preview serves JavaScript identical to the new `dist` output. No tests were run, and no backend restart occurred.
- At 10:27 PM ET, Folio API 0.3.0, preview, local `llama3.2:3b`, SearXNG, and Qdrant returned HTTP 200; authenticated app state showed 86 instruments, no price credentials, and local AI ready. At 10:44 PM ET, Folio API and preview again returned HTTP 200. SQLite `quick_check` returned `ok` with 793 ready and 25 error reviews.
- At 10:44 PM ET, the SearXNG and Google News RSS scheduler rows each showed eight candidate links and zero failures; next scheduled checks are about 10:47 PM ET. GDELT remains at ten failures with zero candidates and its scheduled retry at 1:51 AM ET. Broad Google News feeds remain paused after HTTP 429. SQLite `quick_check` is `ok`; queue has 793 ready and 25 error reviews. Both automatic saved-lead reader tables remain absent from the active DB despite being created by current source. Process-owner, TCP-owner, and Task Scheduler checks are denied; no restart was attempted.
- Archived one 36.1 MiB older snapshot after SHA-256 and manifest verification, then removed only its C: copy. D: now preserves 51 snapshots totaling 1,153,196,032 bytes. C: has 1.14 GiB free (about 142 MiB above the 1 GiB floor); D: has 1.06 GiB free (about 65 MiB above the floor).
- No new package, endpoint, public source, or service was introduced. Visual review could not be completed.

# Scheduled discovery recheck — November 19, 2026, 10:50 PM ET

- The scheduled SearXNG and Google News RSS checks each returned eight candidate links with zero failures; next polls are due around 11:02 PM ET. GDELT remains in saved backoff after ten failures until 1:51 AM ET.
- SQLite `quick_check` returned `ok`; the queue has 793 ready and 25 error reviews. The live DB still lacks both saved-lead reader tables; process-owner inspection is denied, so no restart was attempted.
- The newly compiled price setup is active in the preview, and its JS matches the current `dist`. {space}

## Latest live follow-up — November 19, 2026, 11:19 PM ET

- Folio API, preview, local model, SearXNG, and Qdrant returned HTTP 200. The authenticated live state says local AI is ready. Its 25 failed reviews comprise 2 JSON parse errors, 10 other analysis errors, 1 citation mismatch, 7 evidence/safety rejections, 2 advice rejections, 1 unsupported source-credibility claim, and 2 generic local-review failures. Several SEC retry payloads would fetch SEC again; the remaining publisher excerpts are short and old. No review was retried. Alpaca credentials are absent, so live/semi-live prices remain unconnected.
- The three current source errors are the official issuer-page history check, Federal Reserve press releases (HTTP 404), and GDELT (timeout, on its saved retry). Four sources are partial. HTTP 403/429 pauses and scheduled backoff remain in force; no blocked or timed-out source was forced.
- The official Fed RSS directory still links to `/feeds/press_all.xml`, and that URL returned 404. The official 2026 archive page still lists dated releases. The feed was not replaced with unverified scraping. Official sources checked: [Fed RSS directory](https://www.federalreserve.gov/feeds/feeds.htm) and [2026 release archive](https://www.federalreserve.gov/newsevents/pressreleases/2026-press.htm).
- Enabled the existing per-user Windows sign-in startup via Folio's launcher. Task Scheduler could not be queried, so it used the per-user Startup shortcut. The shortcut points to this installation's guarded launcher with browser opening disabled; it checks the D: model and 1 GiB disk floor, then reuses healthy services. API, preview, model, SearXNG, and Qdrant remained healthy afterward.
- Created `outputs/Folio-Mac-source.zip` (268 files, 1,356,106 bytes) and `outputs/stock-monitor/START-MAC.md`. It includes the Mac launcher, app source, built web UI, and Tauri source; it excludes `data/`, credentials, the private database, Windows runtime, and model files. On Mac, new data goes under `~/Library/Application Support/Folio`; the launcher uses Chrome/Edge app-window mode when available and falls back to the default browser. Python syntax and archive integrity passed; tests were not run, and macOS execution was not available to verify.
- This is a Mac source package, not a signed/notarized `.app` or `.dmg`. The current Windows desktop launch remains the Edge app window; no native NSIS installer is in this checkout. No Rust toolchain is installed here, and the Mac build requires a Mac runner. C: had 1.14 GiB free and D: 1.06 GiB, both above the 1 GiB floor. Keep the existing goal active.

## Shared UI readability and Mac archive refresh — November 19, 2026, 11:40 PM ET

- App-wide page/panel descriptions and actions now use a clearer font size and darker text; mobile inputs are 16 px and calendar filters 11 px.
- Production build passed (1,694 modules), and the live preview returns the updated CSS. API health and local `llama3.2:3b` endpoint are healthy. No service or database restart, no tests, and no data mutation occurred.
- Refreshed the curated Mac source package with the current source/dist: 251 files, 1,091,062 bytes, CRC verified, executable launcher preserved, no private database, credentials, Windows runtime, or model weights.
- Investigated the Fed feed using TinyFish and official Federal Reserve pages. Five category XML feeds are retrievable, but samples did not prove complete fresh coverage; the all-releases link returned 404 in one fetch while an earlier Folio collector parsed 20 items. Preserved existing source configuration and backoff pending a consistent check.
- C: 1.12 GiB free; D: 1.06 GiB free. Visual UI verification remains unavailable, and native Mac/Windows installers still require platform build tools.
- Verified the existing Windows **Folio Market Desk** Desktop shortcut points to the current guarded launcher and icon; the Windows quick-start now calls it out. No new desktop item or duplicate app process was created.

## Windows launch, saved-lead reader migration and preview guard — November 20, 2026

- Created a private compressed SQLite online snapshot before applying the reader migration (`outputs/folio-runtime-activation-2026-11-19.sqlite3.gz`, SHA-256 `d090d3d0b6424b41acdc4b59d09e4d0a8b062b071b05fc7aa23d93eb6abb7880`). Its in-memory snapshot passed `quick_check`, and the compressed payload round-tripped byte-for-byte.
- Identified and stopped only the Folio backend process tree for this workspace data folder; the D: model remained ready. Relaunch applied `web_discovery_article_reads`. SQLite `quick_check` remains `ok`; the reader table has zero rows and the review table has no ratings, so no article reads or AI reviews were queued.
- Fixed `scripts/Open-Folio-Updated-Frontend.ps1`: the preview check now validates HTTP 200 and the current built JavaScript asset instead of incorrectly probing the API on port 4173. PowerShell parsing passed; the preview served `/assets/index-DhxzuJL0.js`.
- The Desktop shortcut points to `scripts/Open-Folio-Windows.cmd`; `data/local-ai.json` points to the D: model. The model, SearXNG, Qdrant and frontend preview returned successfully. API health passed immediately after launch but could not be confirmed from a later Codex command session; verify it in the Windows user session before describing it as live.
- Saved database counts: 81 watching instruments, 2 sold, 3 unverified; 419 sources; 831 discovery leads; 797 ready and 25 error research jobs; 22/23 alert rules enabled; 14/16 issuer feeds enabled; 140 semantic-index rows; zero quote rows. No price credentials were found in saved app state.
- Created the post-migration private snapshot `outputs/folio-reader-migration-2026-11-20.sqlite3.gz` (17,780,834 bytes; SHA-256 `5d16073861a20b72ffe2dd672f0efb4b8e9dc856e279788a057efc916440b9f0`). Its online snapshot passed `quick_check` and compression round-trip validation.
- C: measured 1,144 MiB free and D: 1,089 MiB free after backup, both above the user's 1 GiB floor. No tests were run. Visual inspection was unavailable because the computer-use surface failed to initialize. No native installer was produced; the Mac source package remains D:-independent and still needs a Mac build host for a signed `.app`/`.dmg`.

## Sampled IEX trade history — November 20, 2026

- Integrated the side-build sampled-trade chart into confirmed-company details. The collector reuses Folio's existing Alpaca snapshot request and saves at most one sample every two hours for the IEX feed; it does not add a second polling worker. Samples keep the provider trade timestamp separate from Folio's observation time and are retained for 35 days.
- Added a bounded, authenticated history endpoint and a SQLite table/index. Saving rejects invalid, non-positive, future, and unconfirmed-company observations. The UI collapses repeated timestamps, compares only distinct provider trades, offers 24-hour/7-day/30-day windows, and states that IEX is one exchange rather than consolidated coverage.
- No Alpaca credentials are present in saved app state, so this feature will show its connection prompt until the user later adds an Alpaca account. Existing price charts and news/filing monitoring remain available without it.
- `npm run build` and Python byte-compilation completed successfully; no test suite was run. The API startup created the additive table and the read-only database check returned `quick_check=ok` with 86 instruments. The guarded launcher returned healthy HTTP, an authenticated request returned the new NVDA history response, logout succeeded, and the preview served the rebuilt asset. A second authenticated state check confirmed local AI `ready` on D: and the local model endpoint responding. Alpaca credentials are absent, so the history has zero observations and the price source remains in setup state.
- Refreshed `outputs/Folio-Mac-source.zip` to 254 files / 1,098,652 bytes. Archive CRC and required feature files were verified; it excludes the private database, credentials, model files, Windows runtime, and dependencies. Mac-native app creation still requires a Mac build host.
- C: had 1,184,657,408 bytes free and D: had 1,141,891,072 bytes free at the final check, both above the configured 1 GiB floor. No disk cleanup or reserve change was made.

## IEX trade-interval context and current handoff — November 20, 2026

- Added company-level IEX interval context in the current source build. For two distinct saved trades it compares the same saved check window for SPY, QQQ and SMH, eligible active names from Folio's saved groups, and linked company/topic evidence. Sources are URL-deduplicated and time-bounded. The optional local-AI review cites only saved evidence, separates source facts from inference, and says context does not establish cause. It reuses the existing Alpaca snapshot collector; no second price worker was added.
- `npm run build` passed with TypeScript and Vite (1,699 modules). Python byte-compilation passed for `backend/store.py`, `backend/research/engine.py`, and `backend/server.py`. No tests were run. The company-review panel is included in the built production bundle.
- Refreshed `outputs/Folio-Mac-source.zip` from the latest build: 256 files, 1,112,416 compressed bytes (3,201,522 uncompressed). ZIP CRC and required source/bundle entries pass; the launcher retains mode 0755. The source ZIP excludes databases, model files, dependencies, and Windows-only runtime. `START-MAC.md` now says Mac price review needs its own private Alpaca setup; Mac data remains under `~/Library/Application Support/Folio`, independent of D:.

## Latest continuation check — November 21, 2026

- First-time Folio launches now default to Overview when no explicit route or saved page exists; existing saved navigation choices are kept. TypeScript/Vite production build passed (1,699 modules). The refreshed Mac source ZIP contains the updated source and current `dist`, passed CRC verification (256 entries, 1,112,432 bytes), and excludes private data and model assets.
- Computer Use inspection confirmed the running dashboard is populated: 81 active verified companies, 14 fresh issuer feeds, 22 active alert rules, Local AI ready, and 224 unread alerts. Watchlists, Events, Alerts, and News/Analysis sections load. There are 86 instrument records total (81 watching, 2 sold, 3 unverified) and zero saved prices.
- Read-only database check: SQLite `quick_check=ok`; 918 saved discovery leads and 271 saved alerts. The local API and preview respond, and the loaded company IEX move-review endpoint returned its expected 400 validation response to an empty read-only request. No restart or database write was performed.
- Discovery: Google News RSS and Federal Reserve releases have recent successful checks. SearXNG is currently unreachable; GDELT is on delayed retry after 12 failures; 16 feeds remain paused, including 403/429 responses. Their backoff and access restrictions remain intact. Current free space: C: 8.01 GiB, D: 1.06 GiB. Keep D: above the 1 GiB floor; do not start Docker containers or install large tools.
- TinyFish checked Stooq's official [current](https://stooq.com/db/) and [historical](https://stooq.com/db/h/) market-data pages. The site describes personal-use downloadable data, not a documented programmable endpoint. Folio did not adopt an undocumented quote feed. Prices remain disconnected pending an approved provider connection or a documented suitable source.


## Company news reader and runtime check — November 21, 2026, 4:30 PM ET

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

## Final usability pass — November 21, 2026, 4:59 PM ET

- Simplified the company detail panel in `outputs/stock-monitor/src/App.tsx` and `src/style.css`: optional technical readings are collapsed by default, and the sampled IEX trade-history review only loads after the user opens it. The chart, tracking context, company news, and edit/update actions remain directly available.
- The direct TypeScript project build and Vite production build succeeded (1,699 modules). The combined `pnpm build` command could not resolve a workspace path because Windows returned `EPERM`; no dependency installation was performed. No tests were run.
- Refreshed `outputs/Folio-Mac-source.zip`: 255 entries, 1,115,023 bytes; CRC clean; includes the current app source and all 33 current production files. The Mac launcher executable bit is preserved. The archive excludes private data, credentials, model weights, Windows runtime, tests, and dependencies. SHA-256: `95838e05c49be467ceabfcd334bea39a10c0333d13dfaf310c4591b3cb4e7e0f`.
- Mac remains a D:-independent source launcher that stores data under `~/Library/Application Support/Folio`; this is not a native signed `.app` or `.dmg`. Windows remains on the guarded desktop launcher with the saved Llama 3.2 3B path on D:, a 1 GiB disk floor, and a 5 GiB available-memory gate before loading an idle model.
- This pass did not reach the local API or preview from the current shell, so it does not claim the running Windows service or model was verified or restarted. The current read-only space check found C: at 7.89 GiB free and D: at 1.06 GiB. No database, alert, source schedule, service, or drive contents were changed; no outside code, public endpoint, package, or service was used.

## NVIDIA research feed and Mac package — November 21, 2026, 5:11 PM ET

Added NVIDIA's official Developer Blog Atom feed to the existing idempotent topic-feed seeder. It follows existing polling/backoff, deduplication, and pause controls; general feed mentions create research context only and do not trigger company alerts or automatic local-AI work. The feed responded through TinyFish as Atom XML. NVIDIA's official RSS directory limits individual use to non-commercial information; README and Mac quick start now tell users to keep the feed private and not redistribute content. No open-source project code or dependency was added.

`python -m py_compile backend/tracking.py` passed; no tests were run. The Mac quick start was updated and `outputs/Folio-Mac-source.zip` refreshed with 255 curated files (1,115,257 bytes; SHA-256 `3fa1b5f463da0db5817b21ccf44269044543ced81760e80ab1c5828ebcf13c3a`). ZIP CRC and archived-source equality checks passed, the Mac launcher executable bit is preserved, and private data/model files are excluded.

The feed will be seeded at the next normal monitor startup. This environment could not verify the active monitor/database or collector poll; no service restart or direct DB write was made. Folio's dashboard remained visible in the browser. C: has 7.88 GiB free and D: 1.06 GiB; preserve the 1 GiB reserve, especially on D:. SearXNG and Qdrant remain unavailable per the last verified status.

## November 21, 2026 — Antigravity price and workstation merge

- Compared the Antigravity source tree and the supplied Markdown/PDF export with the main Folio build. Adapted its ticker strip, price flashes, intraday readings, company price alert shortcut, portfolio price-drop scenarios, and financial margins. The strip uses existing authenticated snapshots and dated daily closes. Readings require saved data from the matching provider and date, and the volume-weighted close is labeled as a partial-session estimate.
- The monitoring process has a separate quote polling thread. It targets 15 seconds for real-time Alpaca and one minute for delayed feeds, with backoff on rate limits and access denials. Price alerts require a later timestamp from the same feed to register a crossing. Chart history fetches only when a chart is visible and watches the selected company and feed.
- Reused Folio's authenticated Alpaca and Massive connections. Used TinyFish for public provider research and the browser to inspect the price strip, NVDA alert configuration, and Market data settings. The Antigravity Yahoo/Nasdaq website poller, ingest webhook, simulated quotes, and duplicate dashboards were not merged. No packages were added. The optional 1/5/15 minute momentum indicators, order-book spread, full-session VWAP, audio chime, and WebSocket transport remain unported.
- Saved a private online SQLite backup at work/folio-before-antigravity-20261121-172324.sqlite3 and verified it before restarting the workspace's loopback monitor. API health returned 200 and the active database integrity check returned ok. The price worker saved a fresh setup status. There are zero saved intraday quotes and no usable Alpaca connection yet. No alert was submitted in the browser.
- Python compilation, TypeScript and Vite production builds passed. The final preview served the matching bundle and the Financials chunk containing the new margins. No automated tests were run. Refreshed the D:-independent Mac source bundle, 258 entries, 1,139,207 bytes, SHA-256 016518b159a159fdeba0f01d7a30f13882dbbfcf943e2eed301774e8055e924e. CRC and file comparison passed, and the launcher retained its executable bit. Mac execution was not checked here.
- C: has 7.58 GiB free and D: 1.06 GiB free. No new goal was created.

## November 21, 2026 — News redesign and Antigravity audit

The rebuilt News desk offers direct access to Company feed, Market feed, Market themes, and Sources. Portfolio moved into the primary sidebar. Company feed shows compact expandable headlines, with the original source and reading state close at hand. The expanded story retains related coverage, revisions, reader, local AI, and diary links. The company archive now filters by publication date, exact source, text availability, company/watchlist group, story type, and reading status before pagination. The repeat toggle checks loaded items only. These filters control the display of saved stories. Source collection is managed separately.

Added short 1/5/15-minute price changes when saved matching minute bars are available, and a Treasury curve with dated par yields and the 10-year minus 2-year spread. Reused the existing Treasury collector and source evidence. Fixed a pre-existing missing message field in saved discovery-lead rating responses. No new external code, provider, or dependencies.

See ANTIGRAVITY-AUDIT.md for the complete export comparison and open items. The live preview and local monitor responded after a verified online database backup and restart. The browser verified the reworked News navigation, combined date/story/text filters (105 matches), an exact source filter (31 Techmeme matches), expanded story actions, Treasury, and Sources. TypeScript and Vite built successfully. All 94 frontend tests passed. All 13 discovery tests and the targeted 25 local API, archive, and price-alert tests passed. The initial broad run of 399 backend tests showed six failures, 20 errors, and one skip. Socket permission problems affected the broad run, and all eight identified non-socket failures/errors reproduced against the previous package. The saved-lead error was fixed and verified separately. Full backend suite remains unverified as a clean run. Live quotes still need an eligible provider connection.
The refreshed Mac source archive contains 261 files and passed its CRC and source comparisons. SHA-256 1e29c60af02ad71b4ae2c2613c064af14826c38c41df190fed8e90df7a0cb231. macOS execution was not available to check.
Background discovery now checks saved schedules for SearXNG, GDELT, and Google News RSS in independent monitor workers. A slow provider no longer blocks other discovery providers, filings, or feed updates. Existing provider schedules and backoff still determine when network requests are allowed. Python compilation and the refreshed Mac archive checks passed. The running service has yet to load this change.
Independent discovery workers activated after a verified online backup and a restart of the workspace Windows monitor. API and News preview responded. In an isolated worker check, GDELT, Google News RSS, the main monitor and quote checks ran while SearXNG remained waiting. The running database shows eight last candidates and no failures for Google News RSS. SearXNG and GDELT retain their saved retry times after six and twelve failures respectively.
News Sources now shows status, last success, next eligible check, and last candidate counts for the three discovery providers. Company feed adds a one-click Read article action for saved stories and releases. It reuses the bounded publisher reader and keeps direct publisher links. Browser rendering and publisher coverage were not verified in this pass. TypeScript and Vite passed and the Mac archive was refreshed.
News Read article now prefers public publisher-page text even when saved RSS text exists. View saved feed text remains available. The reader passes the selected text source to analysis and job lookup. An isolated fixture verified the separate read paths, publisher cache, and analysis association. Build and Mac archive checks passed. Windows monitor was backed up and restarted successfully. Publisher-by-publisher live coverage was not measured.

## Publisher reader coverage sample — November 21, 2026 Eastern time

Two of eight sampled article or source links yielded readable publisher text: CNBC (2,947 characters) and Semiconductor Engineering (17,507 characters). Neither reported truncation, which does not establish completeness. Techmeme returned roundup text (378 characters), and Folio now labels that link as a roundup. Reuters disallowed the sample in robots.txt. Financial Times, NYTimes, Associated Press, and NVIDIA Investor Relations returned HTTP 403 for their samples. Outcomes are per page and per request; they do not establish publisher-wide availability. AP was a public comparison link found with TinyFish. The other seven links were already saved in Folio. Checks used Folio's existing bounded reader and retained no article text in the live database. No dependency or provider was added. The production build passed.
News now includes current cached publisher pages in the saved-text filters and has a separate Publisher page saved filter and badge. Archive results include only the presence flag for publisher content. An isolated fixture verified expired and changed-URL entries are excluded. The Windows monitor was reloaded. Live API check read a CNBC article (2,947 characters) and found it through the new filter without adding its body to the result list. Production build and Mac archive checks passed.
Company news publisher pages now share a cached body across saved ticker listings with the exact same source URL. The archive filter and badge use the same rule. An isolated fixture showed one fetch and one cache entry for two tickers, with a different URL and other origins excluded. AI reviews remain tied to the selected story. Mac source archive refreshed. Restart the local service to activate the source change.
Shared publisher cache activated in the Windows monitor. A live Semiconductor Engineering article saved under INTC and MSFT produced one cached body with identical content and fetch timestamp for both listings. The Publisher page saved archive filter returned both. The active database quick_check passed and the local API remained healthy.
News now expands related saved coverage when a publisher page is blocked or unavailable. Matching articles can be loaded into an embedded reader on explicit click; only saved coverage is searched automatically. TypeScript, Vite, and the updated Mac archive passed their checks.
Verified publisher fallback in the Windows browser. A saved Reuters story was blocked by robots.txt and Folio opened Related coverage, showing no close matches in the saved 72-hour window. A saved Financial Times story found one match. Read this article opened that match inside Folio and showed the alternate publisher HTTP 403. No accessible alternate was established by these samples.
Related coverage ranks eligible exact-URL publisher cache matches first and marks them Publisher page saved. Related coverage still applies same ticker, wording, date window, and separate publisher rules. A fixture confirmed cached qualifying candidates move first and unrelated items remain excluded. The Windows service was reloaded and the live related-coverage endpoint returned the new field. Production build and updated Mac archive passed.
News More filters now offers One listing per link. The archive groups matching records by existing URL identity before paging, choosing the newest listing that matches the selected filters, without changing saved records. A fixture verified canonical tracking variants and company filters; live Windows API returned 2,057 listings with grouping off and 1,997 with it on, and no repeated links across the first two pages. TypeScript/Vite and refreshed Mac archive passed.
Added the Overview Market pulse watchlist heatmap with session, 21-session, and 63-session views, watchlist-group filter, comparable market-date gating, explicit missing readings, and clickable ticker details. TypeScript/Vite passed and Mac source package refreshed. Live color/return behavior awaits connected market readings.
Added opt-in alert rule Price above the observed session high. It requires later, fresh, same-feed and same-market-date observations, plus a genuine price crossing and valid provider high. One alert per symbol per market date. An isolated fixture verified feed-switch and equal-timestamp suppression and deduplication. No live rule was enabled; live quotes remain unconnected. Windows monitor restarted healthy. TypeScript, Vite and Mac ZIP integrity passed.
News reader now prefers the publisher article body and offers an expanded reading view. All 20 reader and integration tests passed. Online database backup verified, Windows API healthy after restart, and the served dashboard points to the updated build. Mac source archive passed integrity and reader file comparisons.
Publisher reader distinguishes access restrictions from transient publisher errors and shows an Open at publisher link alongside the saved excerpt. Twelve reader tests and production build passed. Windows monitor restarted healthy. The refreshed Mac source ZIP includes the same reader source and dashboard build and passed integrity and launcher-permission checks.
The saved publisher-text cache now retains up to 250 pages with the same seven-day reuse window. An indexed origin/link lookup supports News filtering and reuse. All 22 article tests passed, the restarted Windows monitor is healthy, the live database uses the index, and the refreshed Mac source archive passed integrity checks.
News Pulse Saved for later now runs the existing in-app article reader from saved stories. Existing links and excerpts remain available. TypeScript/Vite and refreshed Mac source archive passed.
Verified the saved story reader in the browser and identified menu text in a Semiconductor Engineering sample. Recognized the publisher article-body class in the existing parser. A fresh public read yielded 15,974 characters without the menu and without hitting the reader limit. All 13 publisher-reader tests passed. Windows monitor reloaded healthy and Mac ZIP verified. Older cached text expires on its existing schedule.
Article text now uses paragraph spacing and a readable line width in the shared News reader. TypeScript and Vite passed. Updated Mac ZIP passed integrity and source/build comparison.
New publisher reads honor the response or HTML charset, including Windows-1252 for legacy Latin-1 pages. All 14 reader tests passed, Windows monitor restarted healthy, and the refreshed Mac ZIP passed integrity checks.
The publisher metadata fallback now keeps paragraph breaks instead of flattening structured article text. All 15 reader tests passed and the updated Mac ZIP passed integrity checks.
The structured article paragraph fix is live on Windows. The replacement monitor passed the API health check and the News dashboard returned HTTP 200.
Company feed search now includes saved feed text and unexpired publisher body text. Five archive reading tests passed, including expiry and literal search. TypeScript/Vite passed, Windows monitor reloaded healthy, and Mac archive verified.
Raised the new publisher article capture limit from 32,000 to 96,000 characters, with the existing truncation indicator. Twenty-five reader and integration tests passed. Windows monitor restarted healthy and refreshed Mac ZIP passed integrity checks.
Older truncated publisher copies now offer Check for more article text. The refresh uses the existing publisher access and spacing rules and preserves the cached copy if the attempt fails. Eleven integration tests and the production build passed. Windows monitor reloaded healthy and Mac ZIP verified.
The truncated article refresh keeps the saved body when the publisher supplies the same amount of text or less. Article integration tests passed, Windows API healthy after restart, and Mac source ZIP verified.
Market feed Saved for later now has a local search across bookmarks by title, ticker, publisher and excerpt. TypeScript/Vite production build and Mac ZIP integrity passed.
Explicit HTML article bodies in RSS and Atom now preserve paragraph boundaries. RSS and Atom ingestion tests and a paragraph/hidden-script fixture passed. Windows monitor reloaded healthy and Mac ZIP verified.
Atom XHTML content now preserves embedded paragraph markup as plain text and omits scripts from both reader and summary. Atom XHTML fixture and existing Atom HTML test passed. Mac archive refreshed and verified.
The Atom XHTML ingestion change is active in the restarted Windows monitor. The local health endpoint responded successfully.
Port 8080 refused connections and Docker Desktop had no Linux engine pipe. D: was only about 1.06 GiB free; existing services were left alone. SearXNG now reports refused connections and timeouts distinctly on subsequent checks. All 13 discovery tests and Mac ZIP verification passed.
Updated SearXNG connection diagnostics activated in Windows monitor after successful health check. An isolated request to the local service confirmed the port-refusal message. The saved schedule was not overridden.
Added Ars Technica Technology Lab from its official public RSS directory. Direct verification parsed 20 entries with excerpts. The live Windows feed is enabled, Folio restarted healthy, and the updated Mac ZIP passed integrity checks.
Multi-section publisher extraction passed all 16 reader tests and a live Ars Technica sample returned 7,738 characters without truncation. Windows monitor restarted healthy and Mac source archive verified.
The Windows monitor was restarted with FOLIO_LOCAL_ENGINE=llamacpp and FOLIO_LOCAL_URL=http://127.0.0.1:1235 restored. A queued job completed and another started. Future direct restarts must preserve these configured environment values or use the guarded Windows launcher.
After restoring the local model environment, Folio completed a Market & AI briefing and additional source reviews. One latest review quotation was checked against its saved evidence and matched. Queue processing continued.

## Follow-up — mainstream article reading — November 22, 2026, Eastern time

- News now resolves saved Techmeme roundup stories only when one publisher link strongly matches the saved headline, then passes that exact publisher URL through Folio's existing HTTPS, public-address, robots.txt, redirect, request-spacing, access, extraction, and cache checks. Ambiguous matches stop safely. The reader shows the publisher/source attribution, original roundup, an expanded reading view, source link, truncation state, and the local-analysis scope.
- Live browser check on the saved MSFT story matched the headline to CNBC and displayed article paragraphs from the exact CNBC article in Folio. The story remains unread. This confirms one accessible CNBC page; it does not prove full-text availability across publishers. Paywalls, sign-in requirements, robots.txt, and publisher errors remain respected; Folio only displays text it can publicly read.
- Python syntax, 19 publisher-reader tests, 12 article-integration tests, and the Vite production build passed. Refreshed `outputs/Folio-Mac-source.zip` contains 263 entries / 1,159,109 bytes and passed CRC, changed-source, and built-asset checks.
- Verified online backup `work/folio-before-article-reader-activation-2026-11-22.sqlite3` passed SQLite quick_check. The guarded Windows launcher reloaded the one existing monitor using its verified data folder; API 0.3.0 is healthy, the updated preview remains at port 4173, and its monitor PID is 17188. Local AI environment variables remain configured by the launcher. D: is unavailable; the already-running model was not restarted. C: has 8.67 GiB free; no reserve changes or D: writes were made.
- Continue the same Folio build. The next article pass should measure actual availability by mainstream publisher, improve supported extraction only where publishers expose it publicly, and make blocked/partial/full-page outcomes obvious in News. Do not bypass access controls or infer broad publisher coverage from this single live sample.

## Publisher access states in News — November 22, 2026

News More filters now identifies publisher text that was saved, blocked, temporarily unavailable, expired, or not checked recently. Status is saved as bounded metadata; article bodies stay in the existing page cache. Live Windows browser verification showed a NYT request blocked by the publisher, then found that story through the new “Publisher access blocked” filter without marking it read. Restored “Any page status” afterward. The checks passed (12 article integration, 6 News filter, 19 publisher reader, 110 monitor/API tests, and production build). Refreshed `outputs/Folio-Mac-source.zip`: 263 entries / 1,164,228 bytes, CRC and source/assets validation passed. Full article text remains available only where publishers allow public reading; continue measuring coverage by publisher.

## Public article extraction update — November 22, 2026

Added Trafilatura 2.3.1 as a local second-pass article extractor over already-fetched public HTML, with conservative comparison against the built-in reader and all existing source-access checks retained. It is installed in the isolated Windows environment and listed in requirements for Mac setup. Folio was restarted through the guarded launcher after a verified online SQLite backup; API 0.3.0 is healthy and the loaded local model was left running. Live News verification displayed an accessible Ars Technica article in the expanded reader (11,570 characters, ending attribution visible) while keeping it unread; NYT remains marked publisher blocked. This is per-article evidence only, not a promise that every publisher supplies full text. The publisher reader (21), article integration (12), News reading (6), dependency consistency, and refreshed Mac ZIP (263 entries / 1,165,004 bytes, CRC and source/assets checks) passed.
## November 22, 2026 — Publisher feed fallback in News

When an article page is blocked or unavailable, Folio now automatically shows matching publisher-supplied RSS/Atom text where available. The reader labels it as a possible excerpt and records the page access result independently. The action label now reads “Try the public article page.” This does not bypass publisher restrictions or guarantee full text.

Checks: 13 article integration tests, TypeScript, and Vite production build passed. The Windows monitor/API (0.3.0) and preview were healthy after reload; the already-running local model was left in place. The browser showed readable CNBC publisher-page paragraphs for a saved MSFT story. Current coverage evidence is still per-story: NYT is blocked, and this sample does not establish broad access. Private pre-change SQLite backup passed quick_check. Refreshed Mac source bundle: 263 entries / 1,165,281 bytes; CRC, source comparison, and built-asset checks passed; SHA-256 `ee66cc656c440a6f18e6040ec368922b2d549e6ed9cd3b74274728fe47115387`.

## November 22, 2026 — One-click expanded article reading

After the user explicitly opens a story, the reader now expands all text Folio captured, with “Use compact reading view” available. The story is not marked read by loading the text. The reader shows the word count, whether Folio hit its capture limit, whether text came from the publisher feed, and whether completeness remains unverified. Public-page access rules stay unchanged.

Verification: TypeScript/Vite production build passed (1,705 modules). Browser verification showed the saved CNBC story expanded through its final captured paragraph and original-source link; the 384-word capture remains labeled completeness unverified and contains a ticker label plus recommendation headlines among the story paragraphs. This sample is evidence for one accessible page only and shows publisher-specific extraction cleanup remains. The refreshed Mac ZIP has 263 entries / 1,165,536 bytes, SHA-256 `efa8ac571d04fcf2a2107ef554de4a4ee2e3cc3a0f36373052637de5d506abd0`; CRC, current source and distribution contents, private-data exclusions, and executable Mac launcher checks passed. Service-worker cache is `folio-shell-v7`.

C: has about 8.35 GiB free; D: is unavailable. No reserve changes or D: writes were made. Continue the existing Folio goal; no new goal was created. Next News step: measure actual publisher-by-publisher page outcomes and improve extraction only where full text is publicly exposed. No universal full-text coverage is claimed.

## November 22, 2026 — Related-content cleanup in publisher reader

- The built-in publisher reader now recognizes compound classes such as CNBC's `RegularArticle-RelatedQuotes` and `RegularArticle-RelatedContent-1`. The optional Trafilatura second pass now applies documented `prune_xpath` exclusions for related-content, related-quote, and recommendation modules. Article paragraphs after those modules remain readable. This is generic page-markup cleanup, not a CNBC-only extractor.
- Added regression tests using the observed publisher markup and an assertion that Trafilatura receives the pruning rule. Updated `START-MAC.md` and `README.md`. Used the [official Trafilatura extraction documentation](https://trafilatura.readthedocs.io/en/latest/corefunctions.html) to confirm the supported option; no third-party source code was copied and no dependency was added.
- Checks passed: 42 publisher-reader, article integration, and News-reading tests; TypeScript/Vite production build (1,705 modules). `outputs/Folio-Mac-source.zip` now has 263 entries / 1,165,923 bytes, SHA-256 `3e2a2abb1e924656efaf3a9657a29126e774308de70fd6f349615f33f67d52af`. CRC, current distribution/source equality, private-data exclusions, and launcher mode 0755 passed.
- A fresh private database backup at `work/folio-before-publisher-cleanup-20261122-173229.sqlite3` passed SQLite `quick_check`. A guarded Windows start was attempted with automatic startup changes disabled. It refused to launch a second monitor because port 8766 is occupied but does not pass Folio's health check. Process inspection is unavailable in this workspace (CIM access denied; `tasklist` returned an OS error), so no process was stopped and no guard was bypassed. The currently open News screen still contains the earlier 384-word CNBC text with its stock quote and recommendation block; this source fix is not yet active in the Windows runtime. D: is unavailable and the local model was not restarted. No database content or disk reserves were changed beyond the safety backup.
- Next: identify the 8766 listener safely in the Windows desktop, then reload only a verified Folio service and recheck the CNBC article. Continue measuring publisher access individually; subscription blocks and publisher restrictions stay respected. No universal full-text coverage is claimed. Continue the existing Folio goal.

## November 22, 2026 — one-click News article loading

The first click on **Read article** in News Pulse and saved stories now opens the reader and requests text for only that selected story. The action stays on-demand; it does not bulk fetch articles or mark them read. Existing public-page, robots, and publisher-access safeguards and labeled feed fallback remain unchanged. The TypeScript build and Vite production build passed; no tests were run. Updated source archive `outputs/Folio-Mac-source-20261122.zip` contains 263 entries, has SHA-256 `51253f60011c360ad1e2c3e8dea8a148385d0cb9cc323ecc064c640f907965e5`, and passed CRC, built-asset, source, private-file-exclusion, and Mac-launcher checks. The older archive could not be replaced by Windows and remains intact. The UI change is built but has not been activated in the running Windows monitor. D: remains unavailable; do not restart the already loaded model until the drive is reconnected and the existing service is identified.

## News desk layout — November 22, 2026

The Market feed controls now remain visible as a sticky toolbar while scrolling; the evidence timeline is full-width and precedes the secondary theme, briefing, company-coverage, and saved-list panels. Existing source/time/group/event/detail/article-text/AI filters and article reader controls remain in place. TypeScript/Vite build passed (1,705 modules), and the refreshed browser preview visibly loaded the new layout. This does not claim a Windows backend restart. No tests ran or were added and no new package or endpoint was connected. A live sample showed both saved public-page text and a NYT access block; full mainstream coverage is publisher-specific and access limits remain intact.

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

## December 5, 2026 — actionable queue access and Alpaca top-of-book quotes

- Settings → Data & privacy now links directly to Analysis, expands the Local AI review queue, and scrolls it into view. The existing queue search/retry tools handle the work; the diagnostics panel does not duplicate queue controls.
- Existing Alpaca snapshot responses already contain `latestQuote`. Folio now saves its bid/ask, sizes, exchange codes and separate quote timestamp in nullable `live_quotes` columns. The detail panel and shared company hover preview show a timestamped top-of-book spread and midpoint percentage. Stale quotes are labeled. This is not depth-of-book data. Massive snapshots and historical delayed-SIP bars do not populate the field, so those feeds correctly show quote context as unavailable.
- No new package or public API endpoint was added. Folio reuses the configured Alpaca `/v2/stocks/snapshots` request. Official response details: [Snapshots](https://docs.alpaca.markets/us/reference/stocksnapshots-1) and [latest quote fields](https://docs.alpaca.markets/us/reference/stocklatestquotesingle-1).
- The SQLite change is additive: startup adds seven nullable columns if they are missing. No live database was migrated or service restarted in this pass.
- `python -m py_compile backend/store.py backend/providers.py` passed. `npm run build` passed (1,750 modules). Tests were not run. The running service and D: model were not verified during this pass; use the previous runtime snapshot only as dated context.


## Unified ingestion health dashboard — December 5, 2026

- Expanded the existing redacted diagnostics response with oldest queued and running ages plus completed and error totals over the last hour/day. Public-page reads also report blocked and unavailable attempts. Metrics are aggregate only; no job IDs, article text, source URLs, or error payloads are returned. Table/column inspection keeps older database schemas explicit instead of assuming the new telemetry exists.
- Reworked Settings → Data & privacy into a live operations panel for background workers, source groups, SearXNG/GDELT/Google News status and next checks, page-reader/research backlogs, recent outcomes, storage reserves, and saved-record totals. It polls every 30 seconds only while the panel is selected and the browser window is visible.
- No new package, public endpoint, scraper, or database migration was introduced. The panel reuses `/api/diagnostics` and the existing discovery-status endpoint.
- Validation: `python -m py_compile backend/diagnostics.py` passed. `npm run build` passed (TypeScript and Vite; 1,751 modules). No tests were run. No live monitor, database, model, or container was started or restarted. D: was not mounted in this session.

## December 5, 2026 — publisher article coverage

- News → Coverage and activity now includes a 7/30/90-day publisher access summary for distinct URLs already checked or saved by Folio. It groups outcomes by host and reports public text saved, blocked pages, unavailable pages, capture-limit hits, and the latest check. Repeated ticker links to one source URL count once.
- Added a read-only local endpoint, `/api/research/news/publisher-coverage`. It returns aggregate domains and counts only; no URLs, article text, or stored access messages. It does not crawl publishers or issue new article requests.
- Corrected the market-screen audit: drag ordering, presets, panel visibility, and width/height settings already exist; the open dashboard gaps are the market-cap treemap and time-of-day volume view.
- Validation: `python -m py_compile backend/research/engine.py backend/server.py` passed. `npm run build` passed (TypeScript + Vite; 1,751 modules). Tests were not run. Global `git diff --check` reported only a pre-existing trailing blank line in `backend/financials.py`; focused changes are checked separately. No service was started or restarted.

## Same-session Market Pulse charts — December 5, 2026

Market Pulse opens with the tracked-name heatmap and adds a small same-session close chart to each session tile. Charts use saved minute bars from Folio’s existing local chart endpoint, refresh every minute while the heatmap is open and session view is selected, and offer a manual refresh. The endpoint can return up to 80 evenly sampled close points per ticker, reducing transfer size while preserving first and last points; chart labels identify sampled data. If a symbol has no same-session bars or the feed does not match, Folio labels its chart unavailable instead of drawing a misleading line. No live quote feed was activated.

- Reused `/api/market-screen/charts` and the existing `SessionSparkline` component; no package or public endpoint was added.
- `npm run build` passed (TypeScript + Vite; 1,751 modules). `python -m py_compile backend/server.py` passed. Focused `git diff --check` passed with line-ending notices only. Tests and runtime/browser checks were not run; the service was not restarted.

## December 5, 2026 — time-of-day volume panel and refreshed export

- Added a Market Screen panel that compares tracked symbols' completed 15-minute regular-session volume with each symbol's same-time mean across up to five previous saved sessions. A median across symbols is shown; each symbol needs at least three prior-session samples. Stale symbols and incomplete current buckets are excluded at the session level. The panel reads existing saved bars only and refreshes its display every five minutes while visible.
- Added the `/api/market-screen/volume-profile` local API response and a responsive dark/light SVG chart. No external code, package, provider, or scraper was introduced in this feature.
- Verification for this pass: `npm run build` passed (1,752 modules); `python -m py_compile backend/market_screen_volume.py` passed. Tests were not run. The local service and market data freshness were not checked or restarted; D: was unavailable. A production build is not evidence of live functionality.
- Added a separate current-source export addendum with exclusions, feature coverage, open work, package/endpoint notes, and a source-file manifest. The source archive deliberately excludes private database/data folders, credentials, models, dependencies, logs, and the project `work/` directory.

## December 5, 2026 — market-cap treemap and export supplement

- Added standard SEC DEI `EntityCommonStockSharesOutstanding` normalization for instant shares facts. Folio's existing daily CompanyFacts collection will store these when available; the treemap itself makes no outbound SEC request.
- Added `/api/market-screen/treemap` and a lazily loaded, filterable Market Screen panel. Tile area is estimated from the latest eligible reported common shares multiplied by Folio's saved price; colors show saved daily change and filing links/as-of dates are shown. Missing or stale shares/prices are excluded with coverage counts. Estimates are not official real-time market caps and may not resolve multiple share classes.
- Adapted D3 `d3-hierarchy` squarify layout logic under its ISC license; attribution is included in source and `THIRD-PARTY-NOTICES.md`. No dependency or provider was added.
- Checks: `npm run build` passed (TypeScript + Vite; 1,754 modules); `python -m py_compile backend/financials.py backend/market_screen_treemap.py backend/server.py` passed. Tests were not run. The service was not started or restarted and no browser/runtime check was performed. C: had 3.01 GiB free; D: was not detected.
- The supplemental export documents the latest source delta, verification limits, and items kept separate. It excludes personal data, credentials, model weights, installed dependencies, logs, and generated build output.

## December 5, 2026 — regular-session VWAP chart study

- Added shared `src/intradayIndicators.ts` logic for Eastern regular-session VWAP using each saved one-minute bar's typical price (HLC3) weighted by volume. It resets on each session, ignores pre/post-market bars, invalid OHLC, and zero-volume bars, and produces volume-weighted standard-deviation bands.
- The 1D company chart now has toggles for Session VWAP and VWAP σ bands (±1σ and ±2σ). Company intraday context uses the same calculation and labels it as a bar estimate. Exact trade-by-trade VWAP is still unavailable because Folio stores minute bars, not every trade.
- `npm run build` passed (TypeScript + Vite; 1,755 modules). Tests were not run. No browser/service check was done and the live service was not restarted. This feature adds no dependency or external endpoint; it reuses saved bars from the selected provider.

## December 5, 2026 — exchange-session status in price views

- Added a minute-rounded XNYS market schedule to the authenticated `/api/state` response. The shared calendar reports pre-market, regular session, after-hours, and closed states, uses exchange holiday/early-close dates, and returns unavailable rather than guessing when the calendar cannot verify a session.
- Added a compact status badge to the main price tape and Market Screen. It shows the regular open/close or next open; its tooltip says that the exchange clock does not guarantee extended-hours quotes and that provider timestamps remain the quote freshness source.
- Added `exchange-calendars>=4.13.4,<5` to `requirements.txt`. The package is Apache-2.0 and uses its existing XNYS schedule. No new market-data endpoint or scraper was added.
- Python syntax compilation and the TypeScript/Vite production build passed (1,757 modules). Installed `exchange-calendars` 4.13.4 and its declared dependencies into Folio's existing `.venv`; a focused runtime smoke check resolved pre-market, regular, after-hours, weekend-next-session, and Black Friday early-close cases. That check exposed and fixed an empty-calendar truthiness bug. Tests and browser checks were not run. The default global Python remains without the package; the app launcher uses the updated project `.venv`. The health endpoint on the launcher port 8766 did not respond, so no service was restarted. C: had about 2.82 GiB free afterward; D: was not mounted.
# December 6, 2026 — same-time intraday volume pace alerts and v11 export

- Added `intraday_volume_pace` rules to Alerts and the Market Screen company drawer. Completed 15-minute regular-session volume is compared with that ticker's same-feed volume in the same clock-time bucket across up to five prior saved sessions; three samples are required. Rules can target one company, a group, or all confirmed active companies, and emit at most one alert for each ticker/rule/session.
- The signal requires the exchange calendar to confirm an open XNYS session, a fresh minute bar, and an enabled matching rule. Alert copy labels the provider and says volume activity does not establish direction, cause, or return. Daily rule preview identifies this as intraday-only; daily historical replay does not include it.
- Reuses Folio's saved Alpaca/Massive minute bars and existing exchange-calendar integration. No new package, public code, endpoint, or scraper was added. Updated the code map and Antigravity feature audit.
- Static Python compilation and the production frontend build are the planned checks; tests will not be run. Service/browser activation is separate and will not be claimed unless directly verified. D: is currently unavailable.
## December 6, 2026 — mover and market-backdrop chart reliability

- The Market Screen chart endpoint now filters minute bars to each symbol's requested New York session in SQLite before downsampling, and the mover/backdrop cards request up to 120 points per symbol. The shared SVG styles now keep winners, losers, and the market-backdrop charts visible in light and dark themes. Existing `SessionSparkline` remains in use; no package, provider, or public endpoint was added.
- Verification: `npm run build` passed (TypeScript + Vite; 1,761 modules), and `python -m py_compile backend/server.py backend/store.py` passed. Tests were not run. The running service and browser were not checked or restarted; source/build success does not verify live chart data. C: has about 2.46 GiB free after the v15 export; D: was not detected.

## December 6, 2026 — Windows Tauri monitor integration

- Added Windows desktop resource staging for the current Python backend, production frontend, and guarded launcher. Tauri now starts or reuses that monitor without opening a separate browser, receives the actual chosen loopback port from the launcher, and persists that local address for the main and Market Screen windows.
- A newly started Windows desktop monitor uses Tauri's per-user local-app-data path. A healthy existing source-install service is reused; source `data/` is not copied or changed. The Mac's separate data path remains independent of the Windows D: model drive.
- No external code or package was added. The native installer could not be built here: Rust/Cargo and Microsoft C++ Build Tools are absent. Frontend/Python/config/staging checks are required; no native runtime/browser check has been claimed.

## December 6, 2026 — Alpaca WebSocket and v17 platform resources

- Added an optional authenticated `alpaca-py` 0.45.0 stream for stock trades, quotes, and minute bars. Basic IEX prioritizes at most 30 active symbols; REST snapshots remain as fallback for the rest. Stream subscriptions refresh once a minute when the selected feed or prioritized watchlist changes. Current live connection and alert delivery were not verified.
- Added the official SDK package under Apache-2.0, updated third-party notices, and included those notices in the Windows monitor and D:-independent Mac portable packages. The v17 export adds source, verification, coverage, and continuation files alongside refreshed source/build/platform bundles.
- Python compilation and the TypeScript/Vite production build passed; Windows/Mac resource ZIPs and SHA-256 manifests were verified. Tests were not run and no service was started or restarted. C: had about 2.67 GiB free; D: and the local Folio/SearXNG listeners were not detected.


## December 6, 2026 — fresh-quote Portfolio P/L and v19 desktop resources

- Added a lazy-loaded Portfolio P/L panel for fresh position value, movement versus previous close, unrealized P/L, and quote coverage. Calculations use only saved `market_quote` values within each provider's existing freshness window. Partial totals are explicit; stale quotes and daily-bar fallback values are excluded, and average cost is required for unrealized P/L. Fees, dividends, and taxes are excluded.
- Reused existing Folio polling/Alpaca-stream state, provider freshness metadata, and UI libraries; no new endpoint, external code, or package was added. Updated the code map and side-build audit.
- `npm run build` passed: TypeScript and Vite transformed 1,763 modules. The main JS chunk is 508.45 kB and triggered Vite's existing 500 kB advisory. Tests were not run.
- Refreshed the Windows monitor resource stage (126 files) and produced v19 Windows resource and D:-independent Mac portable runtime ZIPs, plus a v18-to-v19 source delta with the full replacement `dist/`. ZIP integrity and source/package manifests passed. The Windows ZIP is not an installer; the Mac ZIP is not a native `.app` or `.dmg`.
- Ports 8765 and 8766 had no listener. The running app and stream were not started, restarted, or verified; source/build/package success does not prove runtime activation. C: had about 1.11 GiB free after packaging; D: was not detected.

## December 6, 2026 — short-horizon price pace context

- Company detail now labels short-term price pace by comparing the latest completed one-minute move with the average per-minute move over five minutes. It distinguishes quickening/easing moves, brief counter-moves, and quiet or near-pace readings; the existing 1m/5m/15m returns remain visible for context.
- The interpretation uses only aligned completed bars from the selected feed and suppresses itself when the quote is outside that provider's freshness window or when the required 1m/5m comparisons are unavailable. Copy describes a heuristic, not a forecast or trading signal.
- Reuses Folio's existing chart bars and feed freshness metadata. No new package, public endpoint, data provider, or copied external code was introduced. Tests were not run. A production build is still required; live prices and runtime behavior were not checked.

## December 6, 2026 — historical portfolio risk estimate

- Added an on-demand authenticated `/api/portfolio/historical-risk` summary and a lazily loaded Portfolio panel. It computes empirical one-session 95% VaR, worst-5% average loss, annualized close-to-close volatility, worst observed session, and maximum drawdown from current entered share quantities held constant across the historical sample.
- The calculation uses saved daily closes only, requires every current holding to share adjacent verified XNYS sessions, skips gaps instead of treating them as one-day returns, reports per-holding price coverage, and requires at least 20 observations. Dollar estimates use the latest common saved-close value and date. The UI explains static-share and historical-model limitations.
- Reuses Folio's existing SQLite bars and `exchange-calendars` schedule. OCC/BIS public risk-method references were consulted and included in the implementation notes; no external code, package, market endpoint, or credential was added. Tests were not run. Build and static Python checks remain required; runtime and private database coverage are unverified.
