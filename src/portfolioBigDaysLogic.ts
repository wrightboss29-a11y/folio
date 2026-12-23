export type BigDayRow = { date: string; from: string; pct: string; spy: string };
export type BigDaysView = { reason: string | null; start: string | null; end: string | null; sessions: number; note: string; rises: BigDayRow[]; falls: BigDayRow[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const day = (v: string) => v.replace(/-/g, '‑');
export const signed = (v: number) => { const t = Math.abs(v).toFixed(2); return t === '0.00' ? '0.00%' : `${v < 0 ? '−' : '+'}${t}%`; };

const REASONS: Record<string, string> = {
  no_holdings: 'No holdings with a quantity above zero yet.',
  too_few_dates: 'Not enough consecutive saved sessions where every holding has a close yet.',
};

function rows(list: unknown): BigDayRow[] {
  if (!Array.isArray(list)) return [];
  const out: BigDayRow[] = [];
  for (const m of list as Record<string, unknown>[]) {
    if (!m || !date(m.date) || !date(m.from) || !num(m.pct) || (m.spy_pct !== null && !num(m.spy_pct))) continue;
    out.push({ date: day(m.date), from: day(m.from), pct: signed(m.pct), spy: num(m.spy_pct) ? signed(m.spy_pct) : '—' });
  }
  return out;
}

/** Rows keep the server's order (largest first). Malformed rows are dropped; an unexpected shape means no panel. */
export function bigDaysView(data: unknown): BigDaysView | null {
  const d = data as Record<string, unknown> | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.rises) || !Array.isArray(d.falls)) return null;
  return { reason: typeof d.reason === 'string' ? REASONS[d.reason] ?? 'Not available right now.' : null, start: date(d.start) ? d.start : null,
    end: date(d.end) ? d.end : null, sessions: num(d.sessions) ? d.sessions : 0, note: typeof d.note === 'string' ? d.note : '', rises: rows(d.rises), falls: rows(d.falls) };
}
