export type DivRow = { key: string; symbol: string; dates: string; amount: string; note: string };
export type SplitRow = { key: string; symbol: string; label: string; text: string; flagged: boolean };
export type DivView = { upcoming: DivRow[]; recent: DivRow[]; splits: SplitRow[]; note: string; reason: string; missing: string };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 4 });
const REASONS: Record<string, string> = {
  no_positions: 'Add a holding to see its dividends.',
  nothing_saved: 'No dividend or split records saved yet. They load slowly in the background and need the Massive data key.',
};

/** GET /api/dividend-calendar -> table rows. "Expected" is declared per-share cash times today's shares; a recent row says whether a cash entry of yours matches. */
export function dividendView(data: unknown): DivView | null {
  const d = data as Record<string, unknown> | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.upcoming) || !Array.isArray(d.recent) || !Array.isArray(d.splits)) return null;
  const rows = (list: unknown[], recent: boolean): DivRow[] => (list as Record<string, unknown>[]).flatMap(r => {
    if (!r || typeof r.symbol !== 'string' || typeof r.ex_date !== 'string' || !num(r.per_share)) return [];
    const dates = `Ex-date ${r.ex_date}${typeof r.pay_date === 'string' ? ` · pays ${r.pay_date}` : ''}`;
    if (recent) {
      const got = r.recorded === true;
      return [{ key: r.symbol + r.ex_date, symbol: r.symbol, dates, amount: `${usd.format(r.per_share)} a share`,
        note: got ? `Matches a dividend in your cash record${num(r.recorded_amount) ? ` (${usd.format(r.recorded_amount)})` : ''}` : 'No matching dividend in your cash record' }];
    }
    return [{ key: r.symbol + r.ex_date, symbol: r.symbol, dates, amount: num(r.expected) ? `About ${usd.format(r.expected)}` : '—',
      note: `${usd.format(r.per_share)} a share${num(r.shares) ? ` × ${r.shares} shares you hold` : ''}` }];
  });
  const splits = (d.splits as Record<string, unknown>[]).flatMap(s => {
    if (!s || typeof s.symbol !== 'string' || typeof s.date !== 'string' || !num(s.from) || !num(s.to) || typeof s.text !== 'string') return [];
    return [{ key: s.symbol + s.date, symbol: s.symbol, label: `${s.date} · ${s.to}-for-${s.from}`, text: s.text, flagged: s.status === 'unadjusted' }];
  });
  return { upcoming: rows(d.upcoming, false), recent: rows(d.recent, true), splits, note: typeof d.note === 'string' ? d.note : '', reason: typeof d.reason === 'string' ? REASONS[d.reason] ?? '' : '',
    missing: Array.isArray(d.unfetched) ? d.unfetched.filter((s): s is string => typeof s === 'string').join(', ') : '' };
}
