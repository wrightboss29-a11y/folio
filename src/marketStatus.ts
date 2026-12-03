import { isFreshQuote } from './marketBreadth.ts';
import type { MarketPriceFeed } from './marketPriceFeed.ts';

type QuoteLike = { timestamp: string | null; feed?: MarketPriceFeed | null; fresh?: boolean | null };
export type MarketStatusKind = 'live' | 'stale' | 'none';
export type MarketStatus = {
  kind: MarketStatusKind;
  /** Newest saved price time (ms), whatever feed it came from; null when nothing is saved. */
  latestAt: number | null;
  /** Quotes from the selected feed inside its freshness window, and all saved quotes. */
  fresh: number;
  total: number;
  /** Saved quotes that come from a different feed than the selected one. */
  otherFeed: number;
};

/**
 * Data-derived market state. It never claims the exchange is open or closed: "live" means at least one
 * saved quote from the selected feed is inside that feed's freshness window.
 */
export function computeMarketStatus(quotes: QuoteLike[], selectedFeed: MarketPriceFeed, timeZone: string, now = Date.now()): MarketStatus {
  const saved = quotes.filter(quote => quote.timestamp && Number.isFinite(Date.parse(quote.timestamp)));
  const fresh = saved.filter(quote => (quote.feed ?? selectedFeed) === selectedFeed && isFreshQuote(quote, timeZone, now)).length;
  const latestAt = saved.reduce<number | null>((best, quote) => Math.max(best ?? 0, Date.parse(quote.timestamp!)), null);
  return { kind: fresh ? 'live' : saved.length ? 'stale' : 'none', latestAt, fresh, total: saved.length,
    otherFeed: saved.filter(quote => quote.feed && quote.feed !== selectedFeed).length };
}

/** U.S. regular cash-session clock in New York (weekdays 9:30-16:00). Exchange holidays are NOT checked. */
export function regularHours(now = Date.now()): 'regular' | 'outside' {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', weekday: 'short', hour: 'numeric', minute: 'numeric', hourCycle: 'h23' })
    .formatToParts(new Date(now)).map(part => [part.type, part.value]));
  const minutes = Number(parts.hour) * 60 + Number(parts.minute);
  return !['Sat', 'Sun'].includes(parts.weekday) && minutes >= 570 && minutes < 960 ? 'regular' : 'outside';
}

const WEEKDAY: Record<string, number> = { Sun: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6 };

/**
 * Minutes until the regular cash session ends (when inside it) or next begins (when outside), by the New York wall clock.
 * Exchange holidays and early closes are NOT checked. shortcut: wall-clock minutes, so the count is an hour off across a clock change; fine for a countdown label.
 */
export function sessionCountdown(now = Date.now()): { state: 'regular' | 'outside'; minutes: number } {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', weekday: 'short', hour: 'numeric', minute: 'numeric', hourCycle: 'h23' })
    .formatToParts(new Date(now)).map(part => [part.type, part.value]));
  const minutes = Number(parts.hour) * 60 + Number(parts.minute);
  let weekday = WEEKDAY[parts.weekday] ?? 1;
  const tradingDay = weekday >= 1 && weekday <= 5;
  if (tradingDay && minutes >= 570 && minutes < 960) return { state: 'regular', minutes: 960 - minutes };
  let days = 0;
  if (!(tradingDay && minutes < 570)) {
    do { days++; weekday = (weekday + 1) % 7; } while (weekday === 0 || weekday === 6);
  }
  return { state: 'outside', minutes: days * 1440 + 570 - minutes };
}

/** "45 min", "2 h 14 min", "3 h", "2 days". */
export function formatCountdown(minutes: number): string {
  const total = Math.max(0, Math.round(minutes));
  if (total < 60) return `${total} min`;
  if (total < 2880) { const h = Math.floor(total / 60), m = total % 60; return m ? `${h} h ${m} min` : `${h} h`; }
  return `${Math.floor(total / 1440)} days`;
}

/** "4 min", "3 h", "2 days"; null for a missing or future time. */
export function compactAge(from: number | null, now = Date.now()): string | null {
  if (from == null || !Number.isFinite(from)) return null;
  const seconds = Math.floor((now - from) / 1000);
  if (seconds < -60) return null;
  if (seconds < 90) return 'under a minute';
  const minutes = Math.round(seconds / 60);
  if (minutes < 90) return `${minutes} min`;
  const hours = Math.round(minutes / 60);
  return hours < 48 ? `${hours} h` : `${Math.round(hours / 24)} days`;
}
