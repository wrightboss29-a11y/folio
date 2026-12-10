# Portfolio historical risk

Folio's Portfolio view exposes a price-only historical risk summary for confirmed current holdings. The authenticated read-only route is `GET /api/portfolio/historical-risk`.

## Method

- Uses each holding's entered current share quantity and up to 253 saved daily bars per symbol.
- Requires all current holdings to have saved closes on both ends of an adjacent, verified XNYS session interval. Missing company bars are reported; dates are not forward-filled or guessed.
- Requires at least 20 aligned one-session returns. The 95% one-day historical VaR is the nearest-rank empirical 5th percentile of those returns. The tail-average metric is the mean of the worst 5% of sampled returns.
- Annualized volatility is the sample standard deviation of one-session portfolio returns multiplied by the square root of 252. Maximum drawdown is calculated from common-date portfolio closes.
- Dollar risk estimates scale the historical percentages by the latest common saved-close portfolio value, and show its date.
- Coverage lists the source labels saved with each symbol's daily bars. Folio does not attempt cross-provider price reconciliation in this estimate.

This is a hypothetical static-share history, not the account's actual past performance. It does not model cash, options, changes in holdings, dividends, fees, or taxes; it is not a maximum-loss bound or a forecast. Small samples make tail estimates unstable. Historical VaR approaches are backward-looking and may miss tail events, as described in the [OCC risk-management guidance](https://www.occ.gov/news-issuances/bulletins/1999/bulletin-1999-2.html) and [BIS supervisory framework](https://www.bis.org/committees/bcbs/basel-framework/standard/srp?allChapters=true&ttdate=2028-04-20).

The calculation uses Folio's existing SQLite price history and `exchange-calendars` XNYS schedule. No new package, public data endpoint, copied external code, or credential was added. The live database and current service were not changed or queried during implementation.
