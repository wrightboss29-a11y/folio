export type UpDownRow = { symbol: string; name: string; up: string; down: string; avgUp: string; avgDown: string; range: string };
export type UpDownView = { reason: string | null; asOf: string | null; note: string; rows: UpDownRow[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const day = (v: string) => v.replace(/-/g, '‑');
const signed = (v: number) => { const t = Math.abs(v).toFixed(2); return t === '0.00' ? '0.00%' : `${v < 0 ? '−' : '+'}${t}%`; };
const count = (v: unknown): v is number => num(v) && v >= 0 && Number.isInteger(v);

const REASONS: Record<string, string> = {
  no_holdings: 'No holdings with a quantity above zero yet.',
  no_prices: 'No saved daily closes yet.',
};

/** Rows keep the server's order. Malformed rows are dropped; an unexpected shape means no panel. */
export function upDownView(data: unknown): UpDownView | null {
  const d = data as { as_of?: unknown; rows?: unknown; note?: unknown; reason?: unknown } | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.rows)) return null;
  const rows: UpDownRow[] = [];
  for (const r of d.rows as Record<string, unknown>[]) {
    if (!r || typeof r.symbol !== 'string' || !r.symbol || !count(r.up) || !count(r.down) || !count(r.flat)) continue;
    const opt = (v: unknown) => num(v) ? signed(v) : '—';
    const best = num(r.best_pct) && date(r.best_date) ? `best ${signed(r.best_pct)} on ${day(r.best_date)}` : '';
    const worst = num(r.worst_pct) && date(r.worst_date) ? `worst ${signed(r.worst_pct)} on ${day(r.worst_date)}` : '';
    const total = r.up + r.down + r.flat;
    const behind = date(r.last_date) && date(d.as_of) && r.last_date < d.as_of ? `saved closes end ${day(r.last_date)}` : '';
    rows.push({ symbol: r.symbol, name: typeof r.name === 'string' && r.name !== r.symbol ? r.name : '', up: String(r.up), down: String(r.down),
      avgUp: opt(r.avg_up_pct), avgDown: opt(r.avg_down_pct),
      range: total === 0 ? 'no back-to-back saved closes in this period' : [best, worst, r.flat ? `${r.flat} unchanged` : '', behind].filter(Boolean).join(' · ') });
  }
  const reason = typeof d.reason === 'string' ? REASONS[d.reason] ?? 'Not available right now.' : null;
  return { reason, asOf: date(d.as_of) ? d.as_of : null, note: typeof d.note === 'string' ? d.note : '', rows };
}
