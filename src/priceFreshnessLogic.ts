// Flags holdings whose saved price is from an earlier session than the newest one among the rows.
// Nothing is estimated or replaced: the label only says when the saved price is from.
import { quoteSessionKey } from './marketBreadth.ts';

type Priced = { metrics?: { value: number | null } | null; market_quote?: { timestamp?: string | null } | null; quote?: { date?: string | null } | null };

const TZ = 'America/New_York';
export const priceFreshnessNote = 'Some prices are from earlier sessions; totals include them as saved.';

const sessionOf = (row: Priced, timeZone: string): string | null => {
  if (row.metrics?.value == null) return null;
  const raw = row.market_quote?.timestamp || row.quote?.date;
  return raw ? quoteSessionKey(raw, timeZone) : null;
};

export function newestSession(rows: Priced[], timeZone = TZ): string | null {
  return rows.reduce<string | null>((best, row) => { const s = sessionOf(row, timeZone); return s && (!best || s > best) ? s : best; }, null);
}

/** "price from Nov 20" (with the year when over 300 days old) when this row's session is older than `newest`; null otherwise (current, unpriced or undated). */
export function stalePriceLabel(row: Priced, newest: string | null, timeZone = TZ): string | null {
  const s = sessionOf(row, timeZone);
  if (!s || !newest || s >= newest) return null;
  // The year is added only when the price is over 300 days older than the newest session, so "Nov 20" cannot be read as last month.
  const old = Date.parse(`${newest}T12:00:00Z`) - Date.parse(`${s}T12:00:00Z`) > 300 * 86_400_000;
  return `price from ${new Date(`${s}T12:00:00Z`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', ...(old && { year: 'numeric' }), timeZone: 'UTC' })}`;
}
