export type TargetRow = { symbol: string; weight: string; target: string; drift: string; tone: 'over' | 'under' | 'none'; held: boolean };
export type TargetView = { rows: TargetRow[]; total: string; unassigned: string; dates: string; reason: string; note: string; targets: { symbol: string; target_pct: number }[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const p1 = (v: number) => `${v.toFixed(1)}%`;
const pts = (v: number) => `${v > 0 ? '+' : ''}${v.toFixed(1)} pts`;
const REASONS: Record<string, string> = {
  no_targets: 'Set a target share for a holding to see how far each one sits from it.',
  no_positions: 'Add a holding to compare it with its target.',
  incomplete_prices: 'A holding has no saved close yet, so weights are not shown.',
  invalid_valuation: 'The holdings could not be valued.',
};

/** GET /api/portfolio/target-weights -> rows with the distance from each target in points. A weight above its target reads "over", below reads "under"; no amounts, no actions. */
export function targetView(data: unknown): TargetView | null {
  const d = data as Record<string, unknown> | null;
  if (!d || typeof d !== 'object' || !Array.isArray(d.rows) || !num(d.targets_total) || !Array.isArray(d.targets)) return null;
  const rows = (d.rows as Record<string, unknown>[]).flatMap((r): TargetRow[] => {
    if (!r || typeof r.symbol !== 'string' || !num(r.weight_pct)) return [];
    const drift = num(r.drift_pts) ? r.drift_pts : null;
    return [{ symbol: r.symbol, weight: p1(r.weight_pct), target: num(r.target_pct) ? p1(r.target_pct) : 'No target', drift: drift == null ? '—' : pts(drift),
      tone: drift == null || Math.abs(drift) < 0.05 ? 'none' : drift > 0 ? 'over' : 'under', held: r.held === true }];
  });
  const dates = Array.isArray(d.price_dates) ? (d.price_dates as unknown[]).filter((x): x is string => typeof x === 'string') : [];
  return { rows, total: p1(d.targets_total), unassigned: p1(Math.max(0, 100 - d.targets_total)), reason: typeof d.reason === 'string' ? REASONS[d.reason] ?? '' : '', note: typeof d.note === 'string' ? d.note : '',
    dates: dates.length === 0 ? '' : dates.length === 1 ? `Closes of ${dates[0]}` : `Closes from different dates: ${dates.join(', ')}`,
    targets: (d.targets as Record<string, unknown>[]).flatMap(t => typeof t.symbol === 'string' && num(t.target_pct) ? [{ symbol: t.symbol, target_pct: t.target_pct }] : []) };
}
