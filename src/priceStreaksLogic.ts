import { dayInZone } from './alertsByCompanyLogic.ts';

export type StreakRaw = { symbol: string; name: string; length: number; from_close: number; to_close: number; pct: number; last_date?: string };
export type StreaksData = { as_of: string | null; up: StreakRaw[]; down: StreakRaw[] };
export type StreakRow = { symbol: string; name: string; text: string; move: string };
export type StreaksView = { asOf: string | null; up: StreakRow[]; down: StreakRow[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

/** "closed higher 4 sessions in a row" / "closed lower 1 session in a row". */
export function streakText(direction: 'up' | 'down', length: number): string {
  return `closed ${direction === 'up' ? 'higher' : 'lower'} ${length} ${length === 1 ? 'session' : 'sessions'} in a row`;
}

function rows(list: unknown, direction: 'up' | 'down', asOf?: unknown): StreakRow[] {
  if (!Array.isArray(list)) return [];
  const out: StreakRow[] = [];
  for (const r of list as Partial<StreakRaw>[]) {
    if (!r || typeof r.symbol !== 'string' || !r.symbol || !num(r.length) || r.length < 2 || !num(r.from_close) || !num(r.to_close) || !num(r.pct)) continue;
    const pct = `${r.pct > 0 ? '+' : ''}${r.pct.toFixed(1)}%`;
    out.push({ symbol: r.symbol, name: typeof r.name === 'string' ? r.name : '', text: streakText(direction, r.length), move: `${r.from_close.toFixed(2)} to ${r.to_close.toFixed(2)} (${pct})${typeof r.last_date === 'string' && typeof asOf === 'string' && r.last_date !== asOf ? ` · to ${r.last_date}` : ''}` });
  }
  return out;
}

/** Null when the data is missing or not the expected shape, so the panel hides against an older service. */
export function streaksView(data: unknown): StreaksView | null {
  const d = data as Partial<StreaksData> | null | undefined;
  if (!d || !Array.isArray(d.up) || !Array.isArray(d.down)) return null;
  // as_of is a market date (YYYY-MM-DD), not a moment: it is shown as is, never moved between time zones.
  const asOf = typeof d.as_of === 'string' ? dayInZone(`${d.as_of}T12:00:00Z`, 'UTC') : null;
  return { asOf, up: rows(d.up, 'up', d.as_of), down: rows(d.down, 'down', d.as_of) };
}
