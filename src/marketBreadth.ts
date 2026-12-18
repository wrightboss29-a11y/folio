import type { Instrument } from './types';
import { marketPriceFeedInfo, type MarketPriceFeed } from './marketPriceFeed.ts';

export type Breadth = { above: number; covered: number; percent: number | null };
export type GroupTrend = {
  group: string;
  names: number;
  above50: Breadth;
  above252: Breadth;
  medianReturn5: number | null;
  medianReturn21: number | null;
  medianVolatility20: number | null;
};

function median(values: number[]): number | null {
  if (!values.length) return null;
  const ordered = [...values].sort((a, b) => a - b);
  const middle = Math.floor(ordered.length / 2);
  return ordered.length % 2 ? ordered[middle] : (ordered[middle - 1] + ordered[middle]) / 2;
}

function breadth(above: number, covered: number): Breadth {
  return { above, covered, percent: covered ? above / covered * 100 : null };
}

const sessionFormats = new Map<string, Intl.DateTimeFormat>();

/** Quote timestamps differ by ticker; compare market sessions, not exact print times. */
export function quoteSessionKey(value: string, timeZone = 'America/New_York'): string {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  const timestamp = new Date(value);
  if (Number.isNaN(timestamp.getTime())) return value.slice(0, 10);
  let format = sessionFormats.get(timeZone);
  if (!format) {
    // Built once per zone: this runs for every tile and row on each refresh. An unknown zone name falls back to market time instead of throwing.
    try { format = new Intl.DateTimeFormat('en-US', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' }); }
    catch { format = new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit' }); }
    sessionFormats.set(timeZone, format);
  }
  const parts = format.formatToParts(timestamp);
  const values = Object.fromEntries(parts.map(part => [part.type, part.value]));
  return `${values.year}-${values.month}-${values.day}`;
}

/** Allow the stated 15-minute SIP delay plus bounded delivery time. */
export function isFreshMarketSnapshot(timestamp: string, timeZone: string, now = Date.now(), feed: MarketPriceFeed = 'iex'): boolean {
  const age = now - Date.parse(timestamp);
  const limit = marketPriceFeedInfo(feed).freshnessMinutes;
  return Number.isFinite(age) && age >= 0 && age <= limit * 60_000 && quoteSessionKey(timestamp, timeZone) === quoteSessionKey(new Date(now).toISOString(), timeZone);
}

/** Prefer the service's own verdict (`fresh`, computed from its clock); fall back to the browser clock when an older service omits it. */
export function isFreshQuote(quote: { timestamp: string | null; feed?: MarketPriceFeed | null; fresh?: boolean | null }, timeZone: string, now = Date.now()): boolean {
  if (typeof quote.fresh === 'boolean') return quote.fresh;
  return !!quote.timestamp && isFreshMarketSnapshot(quote.timestamp, timeZone, now, quote.feed ?? 'iex');
}

/** Groups intentionally overlap when a company belongs to multiple user lists. */
export function buildGroupTrendMap(instruments: Instrument[]): GroupTrend[] {
  const byGroup = new Map<string, Instrument[]>();
  for (const item of instruments) {
    if (item.status !== 'watching' || !item.verified) continue;
    for (const group of item.groups) {
      const bucket = byGroup.get(group) || [];
      bucket.push(item);
      byGroup.set(group, bucket);
    }
  }
  return [...byGroup.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([group, names]) => {
    const medium = names.filter(item => item.quote?.close != null && item.indicators.sma50 != null);
    const fullYear = names.filter(item => item.indicators.vs_sma252_pct != null);
    return {
      group,
      names: names.length,
      above50: breadth(medium.filter(item => item.quote!.close > item.indicators.sma50!).length, medium.length),
      above252: breadth(fullYear.filter(item => item.indicators.vs_sma252_pct! > 0).length, fullYear.length),
      medianReturn5: median(names.flatMap(item => item.indicators.return5_pct == null ? [] : [item.indicators.return5_pct])),
      medianReturn21: median(names.flatMap(item => item.indicators.return21_pct == null ? [] : [item.indicators.return21_pct])),
      medianVolatility20: median(names.flatMap(item => item.indicators.volatility20_pct == null ? [] : [item.indicators.volatility20_pct])),
    };
  });
}
