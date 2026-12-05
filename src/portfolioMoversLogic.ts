export type MoverInput = {
  symbol: string; name: string; status?: string;
  metrics?: { value: number | null; day_change: number | null; weight: number | null } | null;
  position?: { quantity: number } | null;
};
export type PortfolioTotals = { value: number | null; day_change: number | null; day_complete: boolean };
export type MoverRow = { symbol: string; name: string; change: number; points: number | null; weight: number | null };
export type MoversView = { rows: MoverRow[]; total: number; totalPoints: number | null; unpriced: number };

const finite = (n: unknown): n is number => typeof n === 'number' && Number.isFinite(n);

/** Held positions ranked by how many dollars they moved the portfolio today. Holdings without a day change are counted, never guessed. */
export function portfolioMovers(instruments: MoverInput[], totals: PortfolioTotals): MoversView {
  const held = instruments.filter(i => i.position && i.status !== 'sold' && i.status !== 'archived');
  // Points of the portfolio: the holding's dollar move over the portfolio's value before today's moves; only when every holding was priced.
  const before = totals.day_complete && finite(totals.value) && finite(totals.day_change) ? totals.value - totals.day_change : null;
  const rows: MoverRow[] = [];
  for (const i of held) {
    const change = i.metrics?.day_change;
    if (!finite(change)) continue;
    rows.push({ symbol: i.symbol, name: i.name, change, points: before && before > 0 ? change / before * 100 : null, weight: finite(i.metrics?.weight) ? i.metrics!.weight : null });
  }
  rows.sort((a, b) => Math.abs(b.change) - Math.abs(a.change) || a.symbol.localeCompare(b.symbol));
  const total = rows.reduce((sum, r) => sum + r.change, 0);
  return { rows, total, totalPoints: before && before > 0 && rows.length === held.length ? total / before * 100 : null, unpriced: held.length - rows.length };
}

export const signedMoney = (n: number) => `${n < 0 ? '−' : n > 0 ? '+' : ''}${new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 }).format(Math.abs(n))}`;
export const signedPoints = (n: number | null) => n == null ? '—' : `${n < 0 ? '−' : n > 0 ? '+' : ''}${Math.abs(n).toFixed(2)} pts`;
