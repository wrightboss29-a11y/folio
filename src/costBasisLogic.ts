// Pure helpers for the Portfolio "Cost basis" panel. Cost is what you entered (quantity x average cost).
// Value and gain/loss come only from saved prices: an unpriced holding stays null and is left out of totals.
import { sortRows, type SortState } from './tableSort.ts';

export type CostBasisInput = {
  symbol: string;
  position: { quantity: number; avg_cost: number } | null;
  metrics: { value: number | null; unrealized: number | null; unrealized_pct: number | null } | null;
};
export type CostBasisRow = { symbol: string; quantity: number; cost: number; value: number | null; unrealized: number | null; unrealized_pct: number | null };
export type CostBasisTotals = { cost: number; value: number; unrealized: number; unrealized_pct: number | null; priced: number; holdings: number };
export type CostBasisKey = 'symbol' | 'cost' | 'value' | 'unrealized_pct';

const finite = (v: number | null | undefined): v is number => v != null && Number.isFinite(v);

export function costBasisRows(items: CostBasisInput[]): CostBasisRow[] {
  return items.flatMap(({ symbol, position, metrics }) => {
    if (!position || !(position.quantity > 0) || !finite(position.avg_cost)) return [];
    const priced = finite(metrics?.value);
    return [{
      symbol, quantity: position.quantity, cost: position.quantity * position.avg_cost,
      value: priced ? metrics!.value : null,
      unrealized: priced && finite(metrics?.unrealized) ? metrics!.unrealized : null,
      unrealized_pct: priced && finite(metrics?.unrealized_pct) ? metrics!.unrealized_pct : null,
    }];
  });
}

/** Totals over priced holdings only, so cost and value always cover the same shares. Null when nothing is priced. */
export function costBasisTotals(rows: CostBasisRow[]): CostBasisTotals | null {
  const priced = rows.filter(r => r.value != null);
  if (!priced.length) return null;
  const cost = priced.reduce((s, r) => s + r.cost, 0), value = priced.reduce((s, r) => s + r.value!, 0);
  return { cost, value, unrealized: value - cost, unrealized_pct: cost > 0 ? (value - cost) / cost * 100 : null, priced: priced.length, holdings: rows.length };
}

export const sortCostBasis = (rows: CostBasisRow[], sort: SortState<CostBasisKey>) =>
  sortRows(rows, sort, (r, key) => r[key]);
