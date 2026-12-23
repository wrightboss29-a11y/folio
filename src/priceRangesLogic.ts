export type RangeRaw = { symbol: string; name: string; date: string; range_pct: number; avg_range_pct: number; ratio: number; sessions: number; high: number; low: number; close: number };
export type RangeRow = { symbol: string; name: string; range: string; avg: string; ratio: string; detail: string };
export type RangesView = { asOf: string | null; rows: RangeRow[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);

/** Rows keep the server's order (widest compared with its own average first). Malformed rows are dropped; an unexpected shape means no panel. */
export function rangesView(data: unknown): RangesView | null {
  const d = data as { as_of?: unknown; rows?: unknown } | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.rows)) return null;
  const rows: RangeRow[] = [];
  for (const r of d.rows as Partial<RangeRaw>[]) {
    if (!r || typeof r.symbol !== 'string' || !r.symbol || !date(r.date) || !num(r.range_pct) || !num(r.avg_range_pct) || !num(r.ratio) || !num(r.high) || !num(r.low)) continue;
    rows.push({ symbol: r.symbol, name: typeof r.name === 'string' ? r.name : '', range: `${r.range_pct.toFixed(1)}%`, avg: `${r.avg_range_pct.toFixed(1)}%`,
      ratio: `${r.ratio.toFixed(1)}×`, detail: `${r.date.replace(/-/g, '\u2011')} · high ${r.high.toFixed(2)} low ${r.low.toFixed(2)}${num(r.sessions) ? ` · average of ${r.sessions} sessions` : ''}` });
  }
  return { asOf: date(d.as_of) ? d.as_of : null, rows };
}
