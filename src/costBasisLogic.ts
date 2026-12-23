// Pure helpers for the Portfolio "Cost basis" panel. Cost is what you entered (quantity x average cost).
// Value and gain/loss come only from saved prices: an unpriced holding stays null and is left out of totals.
import { sortRows, type SortState } from './tableSort.ts';
import { toCents } from './portfolioMoney.ts';
import { quoteSessionKey } from './marketBreadth.ts';

export type CostBasisInput = {
  symbol: string;
  position: { quantity: number; avg_cost: number } | null;
  metrics: { value: number | null; unrealized: number | null; unrealized_pct: number | null } | null;
  quote?: { date: string } | null;
  market_quote?: { timestamp: string } | null;
};
export type CostBasisRow = { symbol: string; quantity: number; cost: number; value: number | null; unrealized: number | null; unrealized_pct: number | null; asOf?: string | null };
export type CostBasisTotals = { cost: number; value: number; unrealized: number; unrealized_pct: number | null; priced: number; holdings: number };
export type CostBasisKey = 'symbol' | 'cost' | 'value' | 'unrealized_pct';

const finite = (v: number | null | undefined): v is number => v != null && Number.isFinite(v);

export function costBasisRows(items: CostBasisInput[]): CostBasisRow[] {
  return items.flatMap(({ symbol, position, metrics, quote, market_quote }) => {
    if (!position || !(position.quantity > 0) || !finite(position.avg_cost)) return [];
    const priced = finite(metrics?.value);
    return [{
      symbol, quantity: position.quantity, cost: position.quantity * position.avg_cost,
      value: priced ? metrics!.value : null,
      unrealized: priced && finite(metrics?.unrealized) ? metrics!.unrealized : null,
      unrealized_pct: priced && finite(metrics?.unrealized_pct) ? metrics!.unrealized_pct : null,
      // Date of the saved price, in the same order the holding summary uses: a current quote first, else the daily close.
      asOf: !priced ? null : market_quote?.timestamp ? quoteSessionKey(market_quote.timestamp) : quote?.date ?? null,
    }];
  });
}

/** Totals over priced holdings only, so cost and value always cover the same shares. Null when nothing is priced. */
export function costBasisTotals(rows: CostBasisRow[]): CostBasisTotals | null {
  const priced = rows.filter(r => r.value != null);
  if (!priced.length) return null;
  // Whole cents, so totals match the cents shown on each row and a zero gain never prints as -$0.00.
  const costC = priced.reduce((s, r) => s + toCents(r.cost), 0), valueC = priced.reduce((s, r) => s + toCents(r.value!), 0);
  return { cost: costC / 100, value: valueC / 100, unrealized: (valueC - costC) / 100, unrealized_pct: costC > 0 ? (valueC - costC) / costC * 100 : null, priced: priced.length, holdings: rows.length };
}

export const sortCostBasis = (rows: CostBasisRow[], sort: SortState<CostBasisKey>) =>
  sortRows(rows, sort, (r, key) => r[key]);

/** "Prices as of 2026-12-01" or "Prices from 2026-11-28 to 2026-12-01"; empty when no priced row has a date. */
export function priceDatesNote(rows: CostBasisRow[]): string {
  const dates = rows.map(r => r.asOf).filter((d): d is string => !!d).sort();
  if (!dates.length) return '';
  return dates[0] === dates[dates.length - 1] ? `Prices as of ${dates[0]}.` : `Prices from ${dates[0]} to ${dates[dates.length - 1]}, so totals mix sessions.`;
}
