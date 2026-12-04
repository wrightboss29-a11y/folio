// Pure helpers for the value-over-time chart and the archive panel. Gaps stay gaps; nothing is filled or estimated.

export type HistoryPoint = { date: string; value: number | null; missing?: string[] };
export type HistoryData = { days?: number; points?: HistoryPoint[]; complete_points?: number; note?: string };
export type Pt = { x: number; y: number; date: string; value: number };

export const HISTORY_RANGES = [{ label: '1M', days: 30 }, { label: '3M', days: 90 }, { label: '6M', days: 180 }, { label: '1Y', days: 365 }, { label: '2Y', days: 730 }];

import { isNum as num, signedFixed, usd } from './panelFormat.ts';

/** Split the series into runs of saved values. A null value (a date the service reports as a gap) ends a run, so lines are never joined across it. */
export function historyChart(data: HistoryData | null | undefined, width: number, height: number) {
  if (!data || !Array.isArray(data.points)) return null;
  const points = data.points.filter(p => p && typeof p.date === 'string');
  const values = points.map(p => p.value).filter(num);
  if (!values.length) return { segments: [] as Pt[][], gaps: points.length, summary: null };
  const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
  const step = points.length > 1 ? width / (points.length - 1) : 0;
  const segments: Pt[][] = [];
  let run: Pt[] = [];
  points.forEach((p, i) => {
    if (!num(p.value)) { if (run.length) segments.push(run); run = []; return; }
    run.push({ x: points.length > 1 ? i * step : width / 2, y: height - ((p.value - min) / span) * height, date: p.date, value: p.value });
  });
  if (run.length) segments.push(run);
  const all = segments.flat(), first = all[0], last = all[all.length - 1];
  const change = last.value - first.value;
  const pct = first.value ? (change / first.value) * 100 : null;
  const gaps = points.length - values.length;
  const summary = `From ${usd(first.value)} on ${first.date} to ${usd(last.value)} on ${last.date}: ${+change.toFixed(2) > 0 ? '+' : +change.toFixed(2) < 0 ? '-' : ''}${usd(Math.abs(change))}`
    + (pct == null ? '' : ` (${signedFixed(pct, 2)}%)`) + `. ${gaps ? `${gaps} date${gaps === 1 ? '' : 's'} with a missing close left as gaps.` : 'No gaps.'}`;
  return { segments, gaps, summary, min, max, tone: change > 0 ? 'up' : change < 0 ? 'down' : 'flat' };
}

/** Which holdings lack a close on the gap dates, most dates first. Only what the service reports in `missing`. */
export function gapCauses(data: HistoryData | null | undefined): { symbol: string; dates: number }[] {
  const counts = new Map<string, number>();
  for (const p of data?.points ?? []) for (const s of Array.isArray(p?.missing) ? p.missing : []) counts.set(s, (counts.get(s) ?? 0) + 1);
  return [...counts].map(([symbol, dates]) => ({ symbol, dates })).sort((a, b) => b.dates - a.dates || a.symbol.localeCompare(b.symbol));
}

/** The plotted series as CSV. A gap date keeps an empty value cell; nothing is filled in. */
export function historyCsv(data: HistoryData | null | undefined): string {
  const rows = (data?.points ?? []).filter(p => p && typeof p.date === 'string')
    .map(p => [p.date, num(p.value) ? String(p.value) : '', (p.missing ?? []).join(';')].map(cell).join(','));
  return ['Date,Portfolio value,Holdings without a close', ...rows].join('\r\n') + '\r\n';
}

const cell = (text: string) => /^[\s]*[=+\-@]/.test(text) ? `"'${text.replaceAll('"', '""')}"` : /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;

export const pathOf = (run: Pt[]) => run.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join('');

type Inst = { symbol: string; name: string; status: string; position: { quantity: number } | null };
/** Tickers that can be archived: not archived yet and with no current holding (the service refuses those). */
export const archiveCandidates = (items: Inst[] | null | undefined) =>
  (items || []).filter(i => i.status !== 'archived' && !(i.position && i.position.quantity > 0)).sort((a, b) => a.symbol.localeCompare(b.symbol));
