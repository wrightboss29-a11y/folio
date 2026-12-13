export type AnnualRow = { key: string; label: string; cells: string[]; values: (number | null)[]; note?: string };
export type AnnualView = { name: string; columns: string[]; rows: AnnualRow[]; missing: string[]; note: string };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const money = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', notation: 'compact', maximumFractionDigits: 2 });
const count = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 2 });
const pct = (v: number) => `${v.toFixed(1)}%`;
const signed = (v: number) => `${v > 0 ? '+' : ''}${v.toFixed(1)}%`;

const SPEC: { key: string; label: string; from: 'values' | 'derived'; fmt: (v: number) => string }[] = [
  { key: 'revenue', label: 'Revenue', from: 'values', fmt: v => money.format(v) },
  { key: 'revenue_growth_pct', label: 'Revenue growth', from: 'derived', fmt: signed },
  { key: 'gross_margin_pct', label: 'Gross margin', from: 'derived', fmt: pct },
  { key: 'operating_margin_pct', label: 'Operating margin', from: 'derived', fmt: pct },
  { key: 'free_cash_flow', label: 'Free cash flow', from: 'derived', fmt: v => money.format(v) },
  { key: 'fcf_margin_pct', label: 'Free cash flow margin', from: 'derived', fmt: pct },
  { key: 'capex_pct_revenue', label: 'Capex share of revenue', from: 'derived', fmt: pct },
  { key: 'share_change_pct', label: 'Share count change', from: 'derived', fmt: signed },
  { key: 'stock_comp_pct_revenue', label: 'Stock-based pay share of revenue', from: 'derived', fmt: pct },
];

/** GET /api/financials-annual -> a table with one row per measure and a column per fiscal year. Missing stays "—"; nothing is filled in. */
export function annualView(data: unknown): AnnualView | null {
  const d = data as { name?: unknown; years?: unknown; note?: unknown } | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.years)) return null;
  const years = (d.years as Record<string, unknown>[]).filter(y => y && typeof y.period_end === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(y.period_end as string));
  const rows = SPEC.map(({ key, label, from, fmt }) => {
    const values = years.map(y => { const v = (y[from] as Record<string, unknown> | undefined)?.[key]; return num(v) ? v : null; });
    const checks = years.map(y => key === 'share_change_pct' && (y.derived as Record<string, unknown> | undefined)?.share_change_check_split === true);
    return { key, label, values, cells: values.map((v, i) => v == null ? '—' : fmt(v) + (checks[i] ? ' *' : '')),
      note: checks.some(Boolean) ? '* A change this large is more often a stock split than dilution or buybacks; check before reading it.' : undefined };
  });
  // The weighted-average diluted share count itself, for context beside the change.
  const shares = years.map(y => { const v = (y.values as Record<string, unknown> | undefined)?.diluted_shares; return num(v) ? v : null; });
  rows.push({ key: 'diluted_shares', label: 'Diluted shares (weighted average)', values: shares, cells: shares.map(v => v == null ? '—' : count.format(v)), note: undefined });
  const shown: Record<string, string> = { revenue: 'Revenue', gross_profit: 'Gross profit', operating_income: 'Operating income', operating_cash_flow: 'Operating cash flow',
    capital_expenditures: 'Capital expenditures', stock_based_compensation: 'Stock-based pay', diluted_shares: 'Diluted shares' };
  const missing = Object.entries(shown).map(([m, label]) => {
    const ys = years.filter(y => Array.isArray(y.missing) && (y.missing as unknown[]).includes(m)).map(y => (y.period_end as string).slice(0, 4));
    return ys.length ? `${label}: ${ys.join(', ')}` : '';
  }).filter(Boolean);
  return { name: typeof d.name === 'string' ? d.name : '', columns: years.map(y => y.period_end as string), rows, missing,
    note: typeof d.note === 'string' ? d.note : '' };
}

/** Bar heights (0..1 of the span) for a mini chart; null values leave a gap. Bars sit on a zero line when any value is negative. */
export function barHeights(values: (number | null)[]): { h: number; negative: boolean; gap: boolean }[] {
  const real = values.filter(num);
  if (!real.length) return values.map(() => ({ h: 0, negative: false, gap: true }));
  const top = Math.max(0, ...real), bottom = Math.min(0, ...real), span = top - bottom || 1;
  return values.map(v => v == null ? { h: 0, negative: false, gap: true } : { h: Math.abs(v) / span, negative: v < 0, gap: false });
}
