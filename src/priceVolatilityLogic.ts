export type VolatilityRow = { symbol: string; name: string; now: string; usual: string; span: string; rank: string; behind: string };
export type VolatilityView = { asOf: string | null; note: string; rows: VolatilityRow[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const pct = (v: number) => `${v.toFixed(2)}%`;

/** Rows keep the server's order (jumpiest against its own past year first). Malformed rows are dropped; an unexpected shape means no panel. */
export function volatilityView(data: unknown): VolatilityView | null {
  const d = data as { as_of?: unknown; rows?: unknown; note?: unknown } | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.rows)) return null;
  const asOf = date(d.as_of) ? d.as_of : null;
  const rows: VolatilityRow[] = [];
  for (const r of d.rows as Record<string, unknown>[]) {
    if (!r || typeof r.symbol !== 'string' || !r.symbol || !date(r.date)) continue;
    const { now_pct: now, low_pct: low, median_pct: med, high_pct: high, rank_pct: rank } = r;
    if (!num(now) || !num(low) || !num(med) || !num(high) || !num(rank) || rank < 0 || rank > 100) continue;
    rows.push({ symbol: r.symbol, name: typeof r.name === 'string' && r.name !== r.symbol ? r.name : '', now: pct(now), usual: pct(med),
      span: `${pct(low)} to ${pct(high)}`, rank: `${Math.round(rank)}%`,
      behind: asOf && r.date < asOf ? `saved closes end ${r.date.replace(/-/g, '‑')}` : '' });
  }
  return { asOf, note: typeof d.note === 'string' ? d.note : '', rows };
}
