export type BasketRow = { key: string; name: string; kind: 'benchmark' | 'basket'; cells: string[]; sub: string; detail: string; vsSpy: string };
export type BasketsView = { asOf: string; windows: { key: string; start: string | null; end: string }[]; rows: BasketRow[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const signed = (v: number) => `${v > 0 ? '+' : ''}${v.toFixed(1)}%`;
const REASONS: Record<string, string> = { too_few_priced: 'too few priced', not_enough_history: 'not enough history' };
type Member = { symbol?: unknown; pct?: unknown };
const members = (list: unknown) => (Array.isArray(list) ? list as Member[] : []).filter(m => typeof m.symbol === 'string' && num(m.pct)).map(m => `${m.symbol} ${signed(m.pct as number)}`).join(', ');

/** GET /api/theme-baskets -> rows for one selected window (contributors and the gap to SPY follow that window). Bad shape means no panel. */
export function basketsView(data: unknown, windowKey: string): BasketsView | null {
  const d = data as { as_of?: unknown; windows?: unknown; benchmarks?: Record<string, Record<string, unknown>>; baskets?: unknown } | null;
  if (!d || typeof d !== 'object' || !date(d.as_of) || !Array.isArray(d.windows) || !d.benchmarks || !Array.isArray(d.baskets)) return null;
  const windows = (d.windows as Record<string, unknown>[]).filter(w => typeof w.key === 'string' && date(w.end)).map(w => ({ key: w.key as string, start: date(w.start) ? w.start : null, end: w.end as string }));
  if (!windows.length) return null;
  const spy = d.benchmarks.SPY?.[windowKey];
  const rows: BasketRow[] = ['SPY', 'SMH'].map(b => ({ key: b, name: b, kind: 'benchmark' as const, sub: b === 'SPY' ? 'Broad U.S. market' : 'Semiconductors', detail: '', vsSpy: '',
    cells: windows.map(w => { const v = d.benchmarks?.[b]?.[w.key]; return num(v) ? signed(v) : '—'; }) }));
  for (const b of d.baskets as Record<string, unknown>[]) {
    if (typeof b.name !== 'string' || !b.windows || typeof b.windows !== 'object') continue;
    const ws = b.windows as Record<string, Record<string, unknown>>;
    const sel = ws[windowKey];
    const gap = sel && num(sel.pct) && num(spy) ? `${sel.pct - spy > 0 ? '+' : ''}${(sel.pct - spy).toFixed(1)} pts vs SPY` : '';
    const skipped = sel && Array.isArray(sel.skipped) && sel.skipped.length ? ` · skipped (no close on both dates): ${(sel.skipped as string[]).join(', ')}` : '';
    rows.push({ key: b.name, name: b.name, kind: 'basket', sub: `${num(b.members) ? b.members : '?'} names`, vsSpy: gap,
      detail: sel && num(sel.pct) ? `Best: ${members(sel.top) || '—'} · Weakest: ${members(sel.bottom) || '—'}${skipped}` : '',
      cells: windows.map(w => { const c = ws[w.key]; return c && num(c.pct) ? signed(c.pct) : c && typeof c.reason === 'string' ? (REASONS[c.reason] ?? '—') : '—'; }) });
  }
  return { asOf: d.as_of, windows, rows };
}
