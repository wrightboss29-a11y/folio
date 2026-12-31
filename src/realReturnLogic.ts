export type RealReturnView = { reason: string; period: string; stats: { label: string; value: string; sub: string }[]; note: string };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const pct = (v: number) => `${v > 0 ? '+' : ''}${v.toFixed(1)}%`;
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });
const REASONS: Record<string, string> = {
  no_ledger: 'Start recording your trades and cash entries in Folio to see your own return.',
  no_trades: 'No recorded trades yet.',
  trade_without_cash: 'A recorded buy or sell has no matching cash entry, so the return would be wrong. Record the matching cash side to see it.',
  cash_adjustment_in_window: 'A manual cash adjustment is in the record, and it cannot be told apart from a gain or loss, so none is shown.',
  negative_cash: 'Recorded cash goes below zero, which usually means a deposit is missing, so no return is shown.',
  adjustment_in_window: 'A manual quantity adjustment is in the record, and its effect on your return is unknown, so none is shown.',
  opening_unpriced: 'A position you opened has no saved close on its date.',
  no_benchmark: 'SPY has too few saved closes.',
  too_few_dates: 'Fewer than two dates have a saved close for everything you held.',
};

/** GET /api/portfolio/real-return -> a reason, or the time-weighted and money-weighted returns beside SPY. Nothing is shown unless the records support it. */
export function realReturnView(data: unknown): RealReturnView | null {
  const d = data as Record<string, unknown> | null;
  if (!d || typeof d !== 'object' || !('twr_pct' in d)) return null;
  const note = typeof d.note === 'string' ? d.note : '';
  if (typeof d.reason === 'string') return { reason: REASONS[d.reason] ?? 'Not available.', period: '', stats: [], note };
  if (!num(d.twr_pct) || typeof d.start !== 'string' || typeof d.end !== 'string') return null;
  const skipped = num(d.skipped_dates) && d.skipped_dates > 0 ? ` · ${d.skipped_dates} date${d.skipped_dates === 1 ? '' : 's'} skipped for a missing close` : '';
  const added = num(d.deposits) && num(d.withdrawals) ? `${usd.format(d.deposits)} added, ${usd.format(d.withdrawals)} taken out` : '';
  return { reason: '', period: `${d.start} to ${d.end}${skipped}`, note, stats: [
    { label: 'Time-weighted', value: pct(d.twr_pct), sub: 'Ignores when money moved in or out' },
    { label: 'Money-weighted', value: num(d.mwr_pct) ? pct(d.mwr_pct) : '—', sub: added || 'Counts when money moved in or out' },
    { label: 'SPY', value: num(d.spy_pct) ? pct(d.spy_pct) : '—', sub: 'Price change, same dates' },
  ] };
}
