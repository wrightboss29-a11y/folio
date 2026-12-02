import type { SectorBenchmarkQuote } from './types.ts';
import type { SectorRow } from './sectorBreakdown.ts';
import { isFreshQuote, quoteSessionKey } from './marketBreadth.ts';
import type { MarketPriceFeed } from './marketPriceFeed.ts';

const positive = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value > 0;

/**
 * Fill sector funds that have no usable price on the user's list from the service's own
 * `sector_benchmarks` readings. A tracked fund with its own quote or daily close always wins;
 * a benchmark without a close, previous close or timestamp leaves the row as it was (never zero-filled).
 */
export function overlaySectorBenchmarks(rows: SectorRow[], benchmarks: SectorBenchmarkQuote[] | undefined, timeZone: string, now = Date.now(), selectedFeed?: MarketPriceFeed): SectorRow[] {
  if (!benchmarks?.length) return rows;
  const bySymbol = new Map(benchmarks.map(item => [item.symbol.toUpperCase(), item]));
  const filled = rows.map(row => {
    const quote = bySymbol.get(row.symbol);
    if (row.state === 'priced' || !quote || !positive(quote.close) || !positive(quote.previous_close) || !quote.timestamp || !quote.feed || !Number.isFinite(Date.parse(quote.timestamp))) return row;
    return { ...row, state: 'priced' as const, reason: null, changePct: 100 * (quote.close / quote.previous_close - 1), close: quote.close,
      previousClose: quote.previous_close, basis: 'snapshot' as const, feed: quote.feed, asOf: quote.timestamp,
      session: quoteSessionKey(quote.timestamp, timeZone),
      fresh: (selectedFeed == null || quote.feed === selectedFeed) && isFreshQuote(quote, timeZone, now) };
  });
  const latest = filled.flatMap(row => row.state === 'priced' && row.session ? [row.session] : []).sort().at(-1) ?? null;
  return filled.map(row => ({ ...row, olderSession: row.state === 'priced' && latest != null && row.session !== latest }));
}
