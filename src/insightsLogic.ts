// Pure helpers for the allocation, 52-week range, alert strip, breadth chip and backups panels.
// Every function treats missing or malformed data as an explicit empty result, never as zero.

export type AllocationData = { total_value?: number | null; groups?: { name: string; value: number; weight: number; count: number }[]; unpriced?: string[]; as_of?: string | null };
export type RangeData = { symbol?: string; high_52w?: number | null; low_52w?: number | null; last?: number | null; from_high_pct?: number | null; from_low_pct?: number | null; bars?: number | null; as_of?: string | null };
export type AlertStatsData = { days?: number; total?: number; by_kind?: Record<string, number>; by_day?: { date: string; count: number }[] };
export type BreadthData = { up?: number | null; down?: number | null; flat?: number | null; unpriced?: number | null; total?: number | null; as_of?: string | null };
export type BackupData = { name: string; bytes: number; created: string };

import { isNum as num, signedFixed, usd as money } from './panelFormat.ts';
import { formatBytes } from './serviceDetailsLogic.ts';
import { shortDate } from './roundThreeLogic.ts';
import { ALERT_KIND_LABELS } from './alertsHealthLogic.ts';

const asOfText = (v: unknown) => typeof v === 'string' && v ? shortDate(v) : '';

export function unpricedNote(n: number): string {
  return n <= 0 ? '' : n === 1 ? '1 holding has no price and is not counted' : `${n} holdings have no price and are not counted`;
}

export function allocationView(data: AllocationData | null | undefined) {
  if (!data || !Array.isArray(data.groups)) return null;
  const total = num(data.total_value) ? data.total_value : null;
  const rows = data.groups.filter(g => g && typeof g.name === 'string' && num(g.value)).map(g => {
    const weight = num(g.weight) ? g.weight : total ? g.value / total : null;
    return { name: g.name, count: num(g.count) ? g.count : null, value: money(g.value), percent: weight == null ? '—' : `${(weight * 100).toFixed(1)}%`, width: weight == null ? 0 : Math.max(0, Math.min(100, weight * 100)) };
  });
  const unpriced = Array.isArray(data.unpriced) ? data.unpriced.length : 0;
  const names = Array.isArray(data.unpriced) ? data.unpriced.filter(s => typeof s === 'string' && s).join(', ') : '';
  return { rows, total: total == null ? '—' : money(total), unpriced, unpricedNote: unpricedNote(unpriced), unpricedNames: names, asOf: asOfText(data.as_of) };
}

export function rangeView(data: RangeData | null | undefined) {
  if (!data) return null;
  const { high_52w: high, low_52w: low, last } = data;
  if (!num(high) || !num(low) || !num(last) || high <= low) return { ready: false as const, message: 'Not enough saved daily bars' };
  const pct = (v: number | null | undefined) => num(v) ? `${signedFixed(v, 1)}%` : '—';
  return {
    ready: true as const, low: money(low), high: money(high), last: money(last),
    position: Math.max(0, Math.min(100, (last - low) / (high - low) * 100)),
    fromHigh: pct(data.from_high_pct), fromLow: pct(data.from_low_pct),
    basis: `${num(data.bars) ? `Based on ${data.bars} saved daily bars` : 'Based on saved daily bars'}${asOfText(data.as_of) ? ` · as of ${asOfText(data.as_of)}` : ''}`,
    summary: `Last ${money(last)}; 52-week low ${money(low)}, high ${money(high)}; ${pct(data.from_high_pct)} from high and ${pct(data.from_low_pct)} from low.`,
  };
}

export function alertStripView(data: AlertStatsData | null | undefined) {
  if (!data || !Array.isArray(data.by_day) || !num(data.total)) return null;
  const days = data.by_day.filter(d => d && typeof d.date === 'string' && num(d.count));
  const max = Math.max(1, ...days.map(d => d.count));
  const kinds = Object.entries(data.by_kind || {}).filter(([, n]) => num(n) && n > 0).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([kind, count]) => ({ kind: ALERT_KIND_LABELS[kind] ?? kind.replaceAll('_', ' '), count }));  // the same names the rule list uses
  const span = num(data.days) ? data.days : days.length;
  const busiest = days.reduce<typeof days[number] | null>((best, d) => d.count > (best?.count ?? 0) ? d : best, null);
  const summary = `${data.total} alert${data.total === 1 ? '' : 's'} in the last ${span} days` + (busiest ? `; busiest day ${busiest.date} with ${busiest.count}.` : '.');
  return { total: data.total, kinds, summary, bars: days.map(d => ({ date: d.date, count: d.count, height: d.count ? Math.max(8, d.count / max * 100) : 0 })) };
}

export function breadthLabel(data: BreadthData | null | undefined): string | null {
  if (!data || !num(data.up) || !num(data.down) || !num(data.flat)) return null;
  return `Up ${data.up} · Down ${data.down} · Flat ${data.flat}` + (num(data.unpriced) && data.unpriced > 0 ? ` · ${data.unpriced} unpriced` : '');
}

export const breadthAsOf = (data: BreadthData | null | undefined) => asOfText(data?.as_of);

function localTime(d: Date, timeZone?: string) {
  try { return d.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short', timeZone }); }
  catch { return d.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' }); } // unknown zone name: browser zone
}

export function backupRows(list: BackupData[] | null | undefined, timeZone?: string) {
  if (!Array.isArray(list)) return null;
  return list.filter(b => b && typeof b.name === 'string').map(b => {
    const d = new Date(b.created);
    return { name: b.name, size: num(b.bytes) ? formatBytes(b.bytes) : '—', date: Number.isNaN(d.getTime()) ? '—' : localTime(d, timeZone) };
  });
}
