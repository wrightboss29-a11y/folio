export type VsBenchmark = { days: number; benchmark: string; start: string | null; end: string | null; sessions: number; portfolio_pct: number | null; benchmark_pct: number | null; portfolio_max_fall_pct?: number | null; benchmark_max_fall_pct?: number | null; note?: string; reason?: string; holdings?: { symbol: string; pct: number; points?: number }[] };
export type VsRow = { symbol: string; change: string; vs: string; adds: string };
export type VsView = { ok: true; holdings: string; benchmark: string; gap: string; range: string; note: string; rows: VsRow[]; falls: string } | { ok: false; message: string; note: string };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const pct = (n: number) => `${n <= -0.005 ? '−' : n >= 0.005 ? '+' : ''}${Math.abs(n).toFixed(2)}%`;
const REASONS: Record<string, string> = {
  no_holdings: 'Add holdings with saved daily closes to compare them with SPY.',
  no_prices: 'Your holdings have no saved daily closes in this range yet. They are saved once a price source is connected.',
  no_benchmark: 'SPY has no saved daily closes yet. They are saved with your other daily prices once a price source is connected.',
  too_few_dates: 'Fewer than two dates in this range have a saved close for every holding and for SPY.',
};

/** Null when the reply is not the expected shape (an older service), so the panel hides. */
export function vsBenchmarkView(data: unknown): VsView | null {
  const d = data as Partial<VsBenchmark> | null;
  if (!d || typeof d !== 'object' || typeof d.benchmark !== 'string' || !num(d.sessions)) return null;
  const note = typeof d.note === 'string' ? d.note : '';
  if (!num(d.portfolio_pct) || !num(d.benchmark_pct) || !date(d.start) || !date(d.end))
    return { ok: false, message: REASONS[d.reason ?? ''] ?? 'No comparison is available for this range.', note };
  const gap = d.portfolio_pct - d.benchmark_pct, spy = d.benchmark_pct;
  // Each holding over the same dates; its gap to SPY is in percentage points, signed.
  const rows = (Array.isArray(d.holdings) ? d.holdings : []).filter(h => h && typeof h.symbol === 'string' && num(h.pct))
    .map(h => ({ symbol: h.symbol, change: pct(h.pct), vs: pct(h.pct - spy).replace('%', ''), adds: num(h.points) ? pct(h.points).replace('%', '') : '—' }));
  // Older services send no fall figures; then the line is left out.
  const falls = num(d.portfolio_max_fall_pct) && num(d.benchmark_max_fall_pct)
    ? `Largest fall on the shared closes (dates missing a close are skipped): ${pct(d.portfolio_max_fall_pct)} for your holdings, ${pct(d.benchmark_max_fall_pct)} for SPY` : '';
  return { ok: true, holdings: pct(d.portfolio_pct), benchmark: pct(d.benchmark_pct), note, rows, falls,
    gap: Math.abs(gap) < 0.005 ? 'The same as SPY' : `${Math.abs(gap).toFixed(2)} points ${gap > 0 ? 'above' : 'below'} SPY`,
    range: `${d.start} to ${d.end} · ${d.sessions} shared close${d.sessions === 1 ? '' : 's'}` };
}
