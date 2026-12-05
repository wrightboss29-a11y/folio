export type BigMoveRaw = { symbol: string; name: string; date: string; prev_date: string; prev_close: number; close: number; pct: number };
export type BigMoveRow = { key: string; symbol: string; name: string; date: string; move: string; closes: string };
export type BigMovesView = { asOf: string | null; up: BigMoveRow[]; down: BigMoveRow[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const pct = (n: number) => `${n < -0.05 ? '−' : n > 0.05 ? '+' : ''}${Math.abs(n).toFixed(1)}%`;

function rows(list: unknown[]): BigMoveRow[] {
  const out: BigMoveRow[] = [];
  for (const r of list as Partial<BigMoveRaw>[]) {
    if (!r || typeof r.symbol !== 'string' || !r.symbol || !num(r.pct) || !num(r.prev_close) || !num(r.close) || !date(r.date) || !date(r.prev_date)) continue;
    out.push({ key: `${r.symbol}-${r.date}`, symbol: r.symbol, name: typeof r.name === 'string' ? r.name : '', date: r.date, move: pct(r.pct), closes: `${r.prev_close.toFixed(2)} → ${r.close.toFixed(2)}` });
  }
  return out;
}

/** Rows keep the server's order (largest move first). Malformed rows are dropped; an unexpected shape means no panel. */
export function bigMovesView(data: unknown): BigMovesView | null {
  const d = data as { as_of?: unknown; up?: unknown; down?: unknown } | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.up) || !Array.isArray(d.down)) return null;
  return { asOf: date(d.as_of) ? d.as_of : null, up: rows(d.up), down: rows(d.down) };
}
