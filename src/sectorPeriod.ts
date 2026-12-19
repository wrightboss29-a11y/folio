import type { Instrument } from './types.ts';
import type { SectorRow } from './sectorBreakdown.ts';

/**
 * Re-express sector rows as the 5-session price return saved with each tracked fund's completed daily bars.
 * A fund that is not tracked, or has no saved return, gets an explicit row with no bar; nothing is derived or filled in.
 */
export function fiveSessionRows(rows: SectorRow[], instruments: Instrument[]): SectorRow[] {
  const bySymbol = new Map(instruments.map(item => [item.symbol.toUpperCase(), item]));
  const next = rows.map((row): SectorRow => {
    const blank = { ...row, changePct: null, close: null, previousClose: null, basis: null, feed: null, asOf: null, session: null, fresh: null, olderSession: false };
    const item = bySymbol.get(row.symbol);
    if (!item) return { ...blank, state: 'not-tracked', reason: 'Not in your tracked list, so no 5-session history is saved' };
    if (!item.verified || item.status !== 'watching') return { ...blank, state: 'no-price', reason: 'Not confirmed and watched, so no 5-session history is saved' };
    const value = (item.daily_indicators ?? item.indicators)?.return5_pct;
    const daily = item.daily_quote ?? item.quote;
    if (typeof value !== 'number' || !Number.isFinite(value) || !daily?.date) return { ...blank, state: 'no-price', reason: 'No saved 5-session return yet' };
    return { ...blank, state: 'priced', reason: null, changePct: value, close: daily.close, basis: 'daily-close', asOf: daily.date, session: daily.date };
  });
  const latest = next.flatMap(row => row.state === 'priced' && row.session ? [row.session] : []).sort().at(-1) ?? null;
  return next.map(row => ({ ...row, olderSession: row.state === 'priced' && latest != null && row.session !== latest }));
}
