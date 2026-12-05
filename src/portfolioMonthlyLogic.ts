export type MonthlyRow = { month: string; start: string; end: string; portfolio_pct: number; benchmark_pct: number; partial: boolean; to_date?: boolean };
export type Monthly = { months: number; benchmark: string; rows: MonthlyRow[]; note?: string; reason?: string };
export type MonthlyViewRow = { key: string; month: string; holdings: string; benchmark: string; gap: string; partial: boolean };
export type MonthlyView = { ok: true; rows: MonthlyViewRow[]; footnotes: string[]; note: string } | { ok: false; message: string; note: string };

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
export const signed = (n: number) => `${n <= -0.005 ? '−' : n >= 0.005 ? '+' : ''}${Math.abs(n).toFixed(2)}`;
/** 'YYYY-MM' to 'Nov 2026' by string parts, so no time zone can shift the month. */
export function monthLabel(m: string): string {
  const match = /^(\d{4})-(\d{2})$/.exec(m), i = match ? Number(match[2]) - 1 : -1;
  return match && i >= 0 && i < 12 ? `${MONTHS[i]} ${match[1]}` : m;
}
const REASONS: Record<string, string> = {
  no_holdings: 'Add holdings with saved daily closes to see their change month by month.',
  no_prices: 'Your holdings have no saved daily closes in this range yet. They are saved once a price source is connected.',
  no_benchmark: 'SPY has no saved daily closes yet. They are saved with your other daily prices once a price source is connected.',
  too_few_dates: 'Fewer than two dates in this range have a saved close for every holding and for SPY.',
};

/** Null when the reply is not the expected shape (an older service), so the panel hides. */
export function monthlyView(data: unknown): MonthlyView | null {
  const d = data as Partial<Monthly> | null;
  if (!d || typeof d !== 'object' || typeof d.benchmark !== 'string' || !Array.isArray(d.rows)) return null;
  const note = typeof d.note === 'string' ? d.note : '';
  const good = d.rows.filter(r => r && typeof r.month === 'string' && date(r.start) && date(r.end) && num(r.portfolio_pct) && num(r.benchmark_pct));
  if (!good.length) return { ok: false, message: REASONS[d.reason ?? ''] ?? 'No monthly figures are available yet.', note };
  return { ok: true, note,
    rows: good.map(r => ({ key: r.month, month: monthLabel(r.month), holdings: signed(r.portfolio_pct) + '%', benchmark: signed(r.benchmark_pct) + '%',
      gap: signed(r.portfolio_pct - r.benchmark_pct), partial: r.partial === true })),
    footnotes: [...good.filter(r => r.to_date === true).map(r => `${monthLabel(r.month)} is so far this month, to ${r.end}`),
      ...good.filter(r => r.partial === true).map(r => `* ${monthLabel(r.month)} starts on ${r.start}, the first shared close that month`)] };
}
