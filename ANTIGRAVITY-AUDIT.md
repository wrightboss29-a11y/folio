# Antigravity feature audit

Reviewed the source checkout and the master export against the main Folio build. The entries below describe the current implementation and its coverage.

| Exported feature | Main Folio status |
| --- | --- |
| 1. Ticker tape | Adapted. Latest prices in Overview and Watchlists offers a manually scrollable strip, opens company details, and labels the timestamp and feed. |
| 2. Price flashes | Adapted. The strip, price cells, and company detail highlight succeeding snapshots from the same feed and market date. Reduced motion is supported. |
| 3. Tick momentum | Adapted in this pass. Company detail calculates 1, 5, and 15 minute percentage changes if a suitable saved minute bar exists. Velocity classifications are still absent. |
| 4. Bid/ask and depth | Open. Current Folio snapshot storage covers observed prices and bars. A spread needs paired quotes, while market depth needs separate depth data. |
| 5. Relative volume pace | Partial. Completed daily volume ratios are available. Time-of-day relative volume and live surge alerts need comparable intraday history. |
| 6. VWAP and bands | Partial. Company detail shows a volume-weighted average of available saved minute closes. Full-session trade VWAP and bands are open. |
| 7. Session high-low position | Available when the snapshot supplies a valid high and low for the observed price. |
| 8. Price sparklines | Adapted. Company detail plots up to 30 saved minute closes. Per-row sub-minute buffers are open. |
| 9. Portfolio value and P/L | The Portfolio page updates from the monitor snapshots for entered, priced positions. A separate streaming P/L strip is open. |
| 10. Breakout and threshold alerts | Partial. Folio has price crossings, daily-move alerts, and completed-session 52-week high/low alerts. An opt-in intraday rule now detects a move above the prior observed session high. Audio chime remains open. |
| 11. Provider fallback | Partial. Provider selection and saved daily fallback are available. The side build's automatic Yahoo/Nasdaq/Finnhub cascade was omitted. |
| 12. Quote freshness | Available. The timestamp, feed scope, provider delay, and older-snapshot labels appear in the price strip and details. A transport latency ping is open. |
| 13. Opening gap | Available when the selected feed returns opening and prior closing prices. The displayed value is descriptive. |
| 14. Advance/decline breadth | Available in existing market context and breadth views when prices are available. A separate animated header ticker is open. |
| 15. Tick RSI | Partial. Folio has daily and session-updated RSI. Tick-level RSI is open. |
| 16. Streaming endpoint | Partial. Folio polls provider snapshots independently and refreshes the authenticated UI. SSE and WebSocket transport are open. |
| 17. Price alert manager | Adapted. Company detail opens the existing rule form with that ticker selected. Rules remain managed from Alerts. |
| 18. Extended-hours session labeling | Open. Source timestamps are shown, but phase labels and a separate regular-close comparison need provider session context. |
| 19. Intraday true range | Company detail shows intraday true range in dollars and as a percentage of the prior close when the feed provides valid inputs. Completed-session ATR remains available. |
| 20. Standalone quote daemon | Omitted. The main monitor uses documented Alpaca/Massive connections. The side daemon uses undocumented website feeds and a separate ingest interface. |

## Workstation, sources, and performance

| Exported area | Main Folio status |
| --- | --- |
| Interactive chart and company detail | Present. Candlesticks and line chart share indicators, volume, source context, news, and company actions. |
| Market heatmap and dashboard widgets | Partial. Existing views cover group breadth, benchmark context, movers, sources, and headlines. A filterable watchlist heatmap is present in Overview. A market-cap treemap, layout editor, and time-of-day volume dashboard remain open. |
| Portfolio risk and scenarios | Exposure and concentration plus 5%, 10%, and 20% scenarios are available. VaR, correlation-based portfolio volatility, and factor tilts are open. |
| Peer benchmarks | Present via Price comparison and the market benchmark views. Calculations depend on saved comparable prices. |
| Events and earnings | Present with confirmed calendar events, filters, and source-linked stories or reviews. |
| Scraper and source telemetry | Adapted using News Sources, existing source health, and discovery status. Providers retain their own access handling and retry schedules. A unified live pipeline dashboard is open. |
| Audio and notification drawer | Partial. Alerts inbox, quiet hours, system notifications, and eligible push are already present. Synthesized price alert audio and the side drawer are open. |
| Command palette and shortcuts | Ctrl+K search is present, and this pass puts Portfolio in the main sidebar. The side build's letter shortcuts and help overlay are open. |
| Safe scraping | The main app has a bounded, robots-aware publisher and issuer reader and a scheduled web discovery pipeline. It retains its existing public URL and source pacing controls. |
| SEC XBRL | SEC facts, filing links, free cash flow, and three margins are available. The exact side ratios and duplicate endpoint are outside the merge. |
| U.S. Treasury yield curve | The existing collector supplies official dated rates. The new Market themes panel shows the available maturities and calculates the 10-year minus 2-year spread when both are saved. |
| Idempotent ingestion and caching | The main SQLite store uses WAL, validated writes, and several specialized caches. The side connection pool, generic pipeline, and generic cache layer were omitted in favor of app-specific paths. |
| Frontend bundles | Main Folio lazy loads the larger feature screens. The side bundle size reduction figure is from a different build. |

The News redesign adds an archive filter for date, saved source, text availability, story type, watchlist group, and reading state. Archive filters apply before pagination. The possible-repeats toggle compares the currently loaded results. These controls govern what is shown in the app. Source collection is managed from Sources and Settings.
The live preview and local monitor responded after a verified online database backup and restart. The browser verified the reworked News navigation, combined date/story/text filters (105 matches), an exact source filter (31 Techmeme matches), expanded story actions, Treasury, and Sources. TypeScript and Vite built successfully. All 94 frontend tests passed. All 13 discovery tests and the targeted 25 local API, archive, and price-alert tests passed. The initial broad run of 399 backend tests showed six failures, 20 errors, and one skip. Socket permission problems affected the broad run, and all eight identified non-socket failures/errors reproduced against the previous package. The saved-lead error was fixed and verified separately. Full backend suite remains unverified as a clean run. Live quotes still need an eligible provider connection.
