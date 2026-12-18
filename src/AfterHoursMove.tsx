import type { Bar, Instrument, MarketSessionStatus } from './types';
import { marketPriceFeedInfo } from './marketPriceFeed';
import './after-hours-move.css';

type Quote = NonNullable<Instrument['market_quote']>;
type Comparison = { baseline: Bar; quoteAt: number; change: number; changePct: number; feed: string };

const marketDate = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit',
});
const marketTime = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', hour: 'numeric', minute: '2-digit', timeZoneName: 'short',
});
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });

export function afterHoursComparison(
  quote: Quote | null | undefined,
  bars: Bar[],
  marketSession: MarketSessionStatus | null | undefined,
  serverTime: string,
): Comparison | null {
  if (!quote || marketSession?.state !== 'after_hours' || !marketSession.session_date || !marketSession.close_at) return null;
  const quoteAt = Date.parse(quote.timestamp);
  const closeAt = Date.parse(marketSession.close_at);
  const now = Date.parse(serverTime);
  if (![quoteAt, closeAt, now, quote.close].every(Number.isFinite) || quote.close <= 0) return null;
  const feed = marketPriceFeedInfo(quote.feed);
  const age = now - quoteAt;
  if (quoteAt <= closeAt || age < -3000 || age > feed.freshnessMinutes * 60000 ||
      marketDate.format(quoteAt) !== marketSession.session_date) return null;

  // Require the completed final minute from the same provider. Do not treat a
  // stale daily bar or a nearby earlier minute as the regular-session close.
  const baseline = bars
    .filter(bar => {
      const at = Date.parse(bar.date);
      return Number.isFinite(at) && at >= closeAt - 60000 && at < closeAt &&
        marketDate.format(at) === marketSession.session_date && bar.source === feed.barSource &&
        Number.isFinite(bar.close) && bar.close > 0;
    })
    .sort((a, b) => Date.parse(a.date) - Date.parse(b.date))
    .at(-1);
  if (!baseline) return null;
  const change = quote.close - baseline.close;
  const changePct = change / baseline.close * 100;
  if (![change, changePct].every(Number.isFinite)) return null;
  return { baseline, quoteAt, change, changePct, feed: feed.shortName };
}

export default function AfterHoursMove({ quote, bars, marketSession, serverTime }: {
  quote?: Quote | null;
  bars: Bar[];
  marketSession?: MarketSessionStatus | null;
  serverTime: string;
}) {
  if (marketSession?.state !== 'after_hours') return null;
  const comparison = afterHoursComparison(quote, bars, marketSession, serverTime);
  if (!comparison) {
    return <section className="after-hours-move" data-state="unavailable" aria-label="After-hours price comparison">
      <div><strong>After-hours move vs final regular-session bar</strong>
        <small>Waiting for a fresh after-hours quote and the same-feed final regular-session one-minute bar.</small></div>
      <b className="after-hours-move-value">—</b>
    </section>;
  }
  const direction = comparison.change >= 0 ? 'positive' : 'negative';
  const signed = comparison.change > 0 ? '+' : '';
  return <section className="after-hours-move" data-state="ready" aria-label="After-hours price comparison">
    <div><strong>After-hours move vs final regular-session bar</strong>
        <small>{comparison.feed} · baseline {marketTime.format(Date.parse(comparison.baseline.date))} · after-hours quote {marketTime.format(comparison.quoteAt)} · saved one-minute bar, not official consolidated close</small></div>
    <b className={`after-hours-move-value ${direction}`}>{signed}{comparison.changePct.toFixed(2)}% · {signed}{usd.format(comparison.change)}</b>
  </section>;
}
