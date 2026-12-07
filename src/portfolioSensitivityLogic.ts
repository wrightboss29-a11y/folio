export type SensitivityRow = { symbol: string; name: string; beta: string; correlation: string; sessions: string; short: boolean; flat: boolean; behind: string };
export type SensitivityView = { reason: string | null; asOf: string | null; note: string; rows: SensitivityRow[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const fixed = (v: number | null) => v === null ? '—' : `${v < 0 && v.toFixed(2) !== '-0.00' ? '−' : ''}${Math.abs(v).toFixed(2)}`;

const REASONS: Record<string, string> = {
  no_holdings: 'No holdings with a quantity above zero yet.',
  no_benchmark: 'No saved SPY daily closes yet, so there is nothing to compare with.',
};

/** Rows keep the server's order (highest beta first). Malformed rows are dropped; an unexpected shape means no panel. */
export function sensitivityView(data: unknown): SensitivityView | null {
  const d = data as { as_of?: unknown; rows?: unknown; note?: unknown; reason?: unknown } | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.rows)) return null;
  const rows: SensitivityRow[] = [];
  for (const r of d.rows as { symbol?: unknown; name?: unknown; pairs?: unknown; beta?: unknown; correlation?: unknown; last_date?: unknown }[]) {
    if (!r || typeof r.symbol !== 'string' || !r.symbol || !num(r.pairs) || r.pairs < 0) continue;
    if ((r.beta !== null && !num(r.beta)) || (r.correlation !== null && !num(r.correlation))) continue;
    rows.push({ symbol: r.symbol, name: typeof r.name === 'string' && r.name !== r.symbol ? r.name : '', beta: fixed(r.beta as number | null),
      correlation: fixed(r.correlation as number | null), sessions: String(r.pairs), short: r.beta === null && r.pairs < 60,
      flat: r.pairs >= 60 && (r.beta === null || r.correlation === null),
      behind: date(r.last_date) && date(d.as_of) && r.last_date < d.as_of ? `saved closes end ${r.last_date}` : '' });
  }
  const reason = typeof d.reason === 'string' ? REASONS[d.reason] ?? 'Not available right now.' : null;
  return { reason, asOf: date(d.as_of) ? d.as_of : null, note: typeof d.note === 'string' ? d.note : '', rows };
}
