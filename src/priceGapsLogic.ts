export type GapRaw = { symbol: string; name: string; gap_pct: number; close_pct: number; prev_date: string; prev_close: number; date: string; open: number; close: number; source?: string | null };
export type GapRow = { symbol: string; name: string; gap: string; openToClose: string; span: string; source: string };
export type GapsView = { asOf: string | null; rows: GapRow[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const day = (d: string) => d.replace(/-/g, '\u2011'); // non-breaking hyphens: a date never wraps mid-way
const pct = (n: number) => `${n < -0.05 ? '−' : n > 0.05 ? '+' : ''}${Math.abs(n).toFixed(1)}%`;

/** Rows keep the server's order (largest gap either way first). Malformed rows are dropped; an unexpected shape means no panel. */
export function gapsView(data: unknown): GapsView | null {
  const d = data as { as_of?: unknown; rows?: unknown } | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.rows)) return null;
  const rows: GapRow[] = [];
  for (const r of d.rows as Partial<GapRaw>[]) {
    if (!r || typeof r.symbol !== 'string' || !r.symbol || !num(r.gap_pct) || !num(r.close_pct) || !num(r.prev_close) || !num(r.open) || !date(r.prev_date) || !date(r.date)) continue;
    rows.push({ symbol: r.symbol, name: typeof r.name === 'string' ? r.name : '', gap: pct(r.gap_pct), openToClose: pct(r.close_pct),
      span: `${r.prev_close.toFixed(2)} on ${day(r.prev_date)} → open ${r.open.toFixed(2)} on ${day(r.date)}`, source: typeof r.source === 'string' && r.source ? `Source: ${r.source}` : '' });
  }
  return { asOf: date(d.as_of) ? d.as_of : null, rows };
}
