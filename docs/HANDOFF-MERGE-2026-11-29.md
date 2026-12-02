# Folio integration handoff

This is the main Windows source with selected changes from three handoffs. The source package includes the corresponding web build. Treat it as a source merge into a destination with its own settings and database.

## Merged changes

| Origin | Change | Main implementation |
| --- | --- | --- |
| November 29 full Folio ZIP | On-demand saved daily price audit in Technicals, with per-company dates, source labels, missing or stale history, gaps, weekend rows, malformed rows, and mixed-source warnings. A missing-session count requires the optional XNYS calendar. | `src/PriceHistoryAudit.tsx`, `src/priceHistoryAudit.css`, `backend/market_data_audit.py`, `backend/market_calendar.py`, `Store.market_data_history_audit`, `GET /api/market-data/history-audit` |
| November 29 full Folio ZIP | Holding return correlations in Portfolio, limited to 12 confirmed current holdings and windows of 20, 60, 120, or 252 sessions. Each pair shows matching interval coverage. The coefficient requires 20 shared returns and enough variation. The portfolio and bars are read from one SQLite snapshot. | `src/HoldingCorrelation.tsx`, `src/holding-correlation.css`, `backend/portfolio_correlation.py`, `Store.portfolio_return_correlation`, `GET /api/portfolio/correlation` |
| November 8 Folio ZIP | Scoped company coverage check in News and Analysis. Toggle all tracked names, current holdings, or the core and tactical lists. Scope, source status, and text search work together. Source status totals use the same rules as their filters. | `src/NewsPulse.tsx`, `src/news-pulse.css` |
| November 8 Folio ZIP | Broader Market themes vocabulary for power grid and transmission, capacity markets, central banks, sovereign yields, currencies, and financial services. | `src/marketThemeFilters.ts`, `src/MarketThemes.tsx` |
| Antigravity master export 2 | Volume-weighted ±1 and ±2 standard deviation ranges from the same feed's saved minute closes in company detail. The display labels partial-session data as sampled. Price flashes now skip malformed timestamps. | `src/PriceDesk.tsx` |

The local watchlist indicator filter is included in the package. The merged routes use the existing authenticated server. No database schema change is needed for the selected features.

## Verification and activation

- TypeScript and Vite production build passed. Five changed Python modules passed syntax parsing.
- In an isolated, network-disabled Folio instance, both added routes returned 401 before sign-in. After sign-in, the sample audit reported two saved histories and the correlation returned 60 matching intervals with a coefficient. The optional XNYS calendar was unavailable in that check.
- The installed service was kept separate from the disposable preview. Activate the built frontend and updated Python service together through the destination's usual launcher after identifying the service and its database. The browser tool could not open the isolated preview, so the visual check remains open.

## Where to work next

1. Fix the November 29 legacy news journal migration ordering. Create the `event_versions_change_observed` index after adding or confirming `change_kind`. Rehearse the upgrade on a disposable copy of the destination database.
2. Port storylines, the revision timeline, and the company workspace by joining the incoming archive and UI contracts to the existing reader. Keep reading state, source provenance, and list payload size observable.
3. Port portfolio trade and cash import previews, atomic ledger writes and reversals, reconciliation, and flow-adjusted returns as one storage and UI slice.
4. Port report search, notes and pinned reports, captured evidence, and the schedule audit before adding hosted AI or delivery. Preserve each destination schedule and provider choice.
5. Use the existing documented Alpaca/Massive connectors when adding paired bid/ask snapshots, time-of-day volume comparisons, or quote freshness indicators. Validate provider permissions and timestamps before displaying them. The standalone Antigravity daemon and its website endpoints were not integrated.
