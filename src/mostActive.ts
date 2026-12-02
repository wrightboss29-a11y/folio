import type { Instrument } from './types.ts';
import { isFreshMarketSnapshot, quoteSessionKey } from './marketBreadth.ts';
import type { MarketPriceFeed } from './marketPriceFeed.ts';

export type ActiveRow = {
  symbol: string;
  name: string;
  /** Shares traded in the session, exactly as saved (one exchange for snapshots, consolidated for daily bars). */
  volume: number;
  basis: 'snapshot' | 'daily-close';
  feed: MarketPriceFeed | null;
  asOf: string;
  session: string;
  changePct: number | null;
  close: number | null;
  fresh: boolean | null;
};

export type ActiveResult = { session: string | null; rows: ActiveRow[]; eligible: number; withoutVolume: number; earlierSession: number };

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value);

/**
 * Rank confirmed, watched companies by saved share volume for the newest session.
 * Names with no saved volume, or only from an earlier session, are counted but never ranked or filled in.
 */
export function rankMostActive(instruments: Instrument[], timeZone = 'America/New_York', now = Date.now(), limit = 8, selectedFeed?: MarketPriceFeed): ActiveResult {
  const tracked = instruments.filter(item => item.verified && item.status === 'watching');
  const candidates: ActiveRow[] = [];
  for (const item of tracked) {
    const quote = item.market_quote;
    if (quote && finite(quote.volume) && quote.volume > 0 && Number.isFinite(Date.parse(quote.timestamp))) {
      candidates.push({ symbol: item.symbol, name: item.name, volume: quote.volume, basis: 'snapshot', feed: quote.feed, asOf: quote.timestamp,
        session: quoteSessionKey(quote.timestamp, timeZone), changePct: finite(item.indicators.daily_pct) ? item.indicators.daily_pct : null, close: quote.close,
        fresh: (selectedFeed == null || quote.feed === selectedFeed) && isFreshMarketSnapshot(quote.timestamp, timeZone, now, quote.feed) });
      continue;
    }
    const daily = item.daily_quote === undefined ? (quote ? null : item.quote) : item.daily_quote;
    if (daily?.date && finite(daily.volume) && daily.volume > 0) {
      const change = (item.daily_indicators ?? item.indicators)?.daily_pct;
      candidates.push({ symbol: item.symbol, name: item.name, volume: daily.volume, basis: 'daily-close', feed: null, asOf: daily.date,
        session: quoteSessionKey(daily.date, timeZone), changePct: finite(change) ? change : null, close: daily.close, fresh: null });
    }
  }
  const session = candidates.map(row => row.session).sort().at(-1) ?? null;
  const current = candidates.filter(row => row.session === session);
  // Snapshot volume is one exchange (IEX); daily-bar volume is consolidated. Raw sizes are not comparable,
  // so rank fresh snapshots, then stale snapshots, then daily closes, each group by its own volume.
  const group = (row: ActiveRow) => row.basis === 'snapshot' ? (row.fresh ? 0 : 1) : 2;
  current.sort((a, b) => group(a) - group(b) || b.volume - a.volume || a.symbol.localeCompare(b.symbol));
  return { session, rows: current.slice(0, limit), eligible: tracked.length, withoutVolume: tracked.length - candidates.length, earlierSession: candidates.length - current.length };
}

export function formatVolume(value: number): string {
  if (!Number.isFinite(value)) return '—';
  if (value >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
  if (value >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
  if (value >= 1e3) return `${(value / 1e3).toFixed(1)}K`;
  return String(Math.round(value));
}
