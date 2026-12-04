// Pure helpers for the Portfolio table and the summary strips. Nothing here estimates a price:
// a holding without a saved price has null metrics and is labelled, never filled in.
export type HoldingRow = {
  symbol: string;
  position: { quantity: number; avg_cost: number } | null;
  metrics: { value: number | null; unrealized: number | null; unrealized_pct: number | null; day_change: number | null; weight: number | null } | null;
  indicators?: Record<string, number | null>;
};
export const TECHNICAL_SORT_KEYS = ['rsi14', 'range52_pct', 'return21_pct', 'volatility20_pct', 'atr14_pct', 'bb_pct_b20', 'adx14', 'drawdown20'] as const;
export type TechnicalSortKey = typeof TECHNICAL_SORT_KEYS[number];
export type HoldingSortKey = 'symbol' | 'value' | 'day_change' | 'unrealized' | 'weight' | TechnicalSortKey;
export type HoldingSort = { key: HoldingSortKey; dir: 'asc' | 'desc' };
export type HoldingFilter = 'all' | 'priced' | 'unpriced';
export const HOLDING_SORT_KEYS: readonly HoldingSortKey[] = ['symbol', 'value', 'day_change', 'unrealized', 'weight']; // saved choice only; technical sorts are not persisted
export type PortfolioTotals = { value: number | null; unrealized: number | null; day_change: number | null; priced: number; stale_priced?: number; oldest_price_at?: string | null; newest_price_at?: string | null; positions: number; complete: boolean; day_complete: boolean };

const sortValue = (row: HoldingRow, key: HoldingSortKey): number | string | null =>
  key === 'symbol' ? row.symbol : (TECHNICAL_SORT_KEYS as readonly string[]).includes(key) ? row.indicators?.[key] ?? null : row.metrics?.[key as 'value' | 'day_change' | 'unrealized' | 'weight'] ?? null;

/** Sorts a copy. Holdings with no value for the column always go last, in either direction. */
export function sortHoldings<T extends HoldingRow>(rows: T[], sort: HoldingSort | null): T[] {
  if (!sort) return rows;
  const sign = sort.dir === 'asc' ? 1 : -1;
  return [...rows].sort((a, b) => {
    const x = sortValue(a, sort.key), y = sortValue(b, sort.key);
    if (x == null || y == null) return x == null && y == null ? a.symbol.localeCompare(b.symbol) : x == null ? 1 : -1;
    return (typeof x === 'string' ? x.localeCompare(y as string) : x - (y as number)) * sign || a.symbol.localeCompare(b.symbol);
  });
}

export function filterHoldings<T extends HoldingRow>(rows: T[], filter: HoldingFilter): T[] {
  return filter === 'all' ? rows : rows.filter(row => (row.metrics?.value != null) === (filter === 'priced'));
}

/** Click on a header: first click sorts descending (largest first), then ascending, then back to the default order. */
export function nextSort(current: HoldingSort | null, key: HoldingSortKey): HoldingSort | null {
  if (!current || current.key !== key) return { key, dir: key === 'symbol' ? 'asc' : 'desc' };
  const first = key === 'symbol' ? 'asc' : 'desc';
  return current.dir === first ? { key, dir: first === 'asc' ? 'desc' : 'asc' } : null;
}

const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 });
export const signedMoney = (v: number | null | undefined) => v == null ? '—' : `${v >= 0.005 ? '+' : v <= -0.005 ? '−' : ''}${usd.format(Math.abs(v))}`;

/** One line saying how much of the portfolio the totals cover. Empty when there are no holdings. */
export function coverageLabel(p: Pick<PortfolioTotals, 'priced' | 'positions' | 'complete' | 'stale_priced' | 'oldest_price_at' | 'newest_price_at'>): string {
  if (!p.positions) return '';
  const stale = p.stale_priced ? ` · ${p.stale_priced} priced from a quote that is no longer current` : '';
  // Prices from different sessions are summed together; say so when the oldest is two or more days behind the newest.
  const day = (stamp?: string | null) => stamp ? Date.parse(stamp.slice(0, 10)) : NaN;
  const spread = (day(p.newest_price_at) - day(p.oldest_price_at)) / 86_400_000;
  const mixed = spread >= 2 ? ` · oldest price is from ${p.oldest_price_at!.slice(0, 10)}, so totals mix sessions` : '';
  return `${p.priced} of ${p.positions} holding${p.positions === 1 ? '' : 's'} priced${p.complete ? '' : ' · totals leave out unpriced holdings'}${stale}${mixed}`;
}

/** Today's change for the summary strip: the amount, plus a note when it is partial or missing. */
export function todayLabel(p: Pick<PortfolioTotals, 'day_change' | 'day_complete' | 'positions'>): { value: string; note: string } {
  if (!p.positions) return { value: '—', note: 'Add holdings to see today’s change' };
  if (p.day_change == null) return { value: '—', note: 'No previous close saved for your holdings yet' };
  return { value: signedMoney(p.day_change), note: p.day_complete ? 'Since the previous close' : 'Partial: some holdings have no previous close' };
}
