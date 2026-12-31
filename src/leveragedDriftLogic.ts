export type DriftCell = { main: string; sub: string; reason: string };
export type DriftRow = { symbol: string; name: string; label: string; cells: DriftCell[] };
export type DriftView = { windows: string[]; rows: DriftRow[]; note: string };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const signed = (v: number, unit = '%') => `${v > 0 ? '+' : ''}${v.toFixed(1)}${unit}`;
const REASONS: Record<string, string> = {
  no_stock_prices: 'No saved prices for the stock', no_fund_prices: 'No saved prices for the fund', no_shared_sessions: 'No shared saved sessions',
  not_enough_history: 'Not enough saved history', mismatched_sessions: 'A session is saved for only one of them', too_few_sessions: 'Too few saved sessions',
  gap_between_sessions: 'A gap of more than 4 days between saved sessions',
};

/** GET /api/leveraged-drift -> one row per fund, one cell per span. A span with a reason shows the reason, never a number. */
export function driftView(data: unknown): DriftView | null {
  const d = data as { windows?: unknown; rows?: unknown; note?: unknown } | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.windows) || !Array.isArray(d.rows)) return null;
  const windows = (d.windows as unknown[]).filter((w): w is string => typeof w === 'string');
  const rows: DriftRow[] = [];
  for (const r of d.rows as Record<string, unknown>[]) {
    if (!r || typeof r.symbol !== 'string' || typeof r.underlying !== 'string' || !num(r.multiple) || !r.windows || typeof r.windows !== 'object') continue;
    const ws = r.windows as Record<string, Record<string, unknown>>;
    rows.push({ symbol: r.symbol, name: typeof r.name === 'string' ? r.name : '', label: `${r.multiple}× ${r.underlying}`,
      cells: windows.map(k => {
        const c = ws[k];
        if (c && num(c.fund_pct) && num(c.simple_pct) && num(c.model_pct) && num(c.gap_pts))
          return { main: `Fund ${signed(c.fund_pct)}`, sub: `${r.multiple}× stock ${signed(c.simple_pct)} · gap ${signed(c.gap_pts, ' pts')} · daily-reset model ${signed(c.model_pct)}`, reason: '' };
        return { main: '—', sub: '', reason: REASONS[String(c?.reason)] ?? 'Not available' };
      }) });
  }
  return { windows, rows, note: typeof d.note === 'string' ? d.note : '' };
}
