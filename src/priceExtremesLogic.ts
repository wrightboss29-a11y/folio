export type ExtremeRow = { symbol: string; name: string; close: string; label: string; detail: string };
export type ExtremesView = { asOf: string | null; rows: ExtremeRow[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const day = (v: string) => v.replace(/-/g, '‑');

/** Rows keep the server's order (highs first, longest window first). Malformed rows are dropped; an unexpected shape means no panel. */
export function extremesView(data: unknown): ExtremesView | null {
  const d = data as { as_of?: unknown; rows?: unknown } | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.rows)) return null;
  const asOf = date(d.as_of) ? d.as_of : null;
  const rows: ExtremeRow[] = [];
  for (const r of d.rows as Record<string, unknown>[]) {
    if (!r || typeof r.symbol !== 'string' || !r.symbol || (r.kind !== 'high' && r.kind !== 'low') || !num(r.sessions) || !num(r.close)
      || !num(r.prev_extreme) || !date(r.prev_date) || !date(r.date) || !date(r.first_date)) continue;
    const word = r.kind === 'high' ? 'high' : 'low';
    rows.push({ symbol: r.symbol, name: typeof r.name === 'string' && r.name !== r.symbol ? r.name : '', close: r.close.toFixed(2),
      label: `${r.sessions}‑session ${word}`,
      detail: `previous ${word} ${r.prev_extreme.toFixed(2)} on ${day(r.prev_date)} · window from ${day(r.first_date)}${asOf && r.date < asOf ? ` · close of ${day(r.date)}` : ''}` });
  }
  return { asOf, rows };
}
