export type DrawdownRaw = { symbol: string; name: string; max_pct: number; peak_date: string; peak_close: number; trough_date: string; trough_close: number; from_high_pct: number; bars: number; first_date?: string; last_date?: string };
export type DrawdownRow = { symbol: string; name: string; fall: string; span: string; fromHigh: string; covers: string };
export type DrawdownsView = { asOf: string | null; rows: DrawdownRow[] };

const covers = (first: unknown, last: unknown, asOf: unknown) => date(first) && date(last) ? `Saved closes ${first} to ${last}${date(asOf) && last !== asOf ? ' (not yet refreshed to the newest session)' : ''}` : '';

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const pct = (n: number) => `${n < -0.05 ? '−' : n > 0.05 ? '+' : ''}${Math.abs(n).toFixed(1)}%`;

/** Rows keep the server's order (deepest fall first). Malformed rows are dropped; an unexpected shape means no panel. */
export function drawdownsView(data: unknown): DrawdownsView | null {
  const d = data as { as_of?: unknown; rows?: unknown } | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.rows)) return null;
  const rows: DrawdownRow[] = [];
  for (const r of d.rows as Partial<DrawdownRaw>[]) {
    if (!r || typeof r.symbol !== 'string' || !r.symbol || !num(r.max_pct) || !num(r.from_high_pct) || !num(r.peak_close) || !num(r.trough_close) || !date(r.peak_date) || !date(r.trough_date)) continue;
    rows.push({ symbol: r.symbol, name: typeof r.name === 'string' ? r.name : '', fall: pct(r.max_pct),
      span: r.max_pct === 0 ? 'no fall in the saved closes' : `${r.peak_close.toFixed(2)} on ${r.peak_date} to ${r.trough_close.toFixed(2)} on ${r.trough_date}`, fromHigh: pct(r.from_high_pct), covers: covers(r.first_date, r.last_date, d.as_of) });
  }
  return { asOf: date(d.as_of) ? d.as_of : null, rows };
}
