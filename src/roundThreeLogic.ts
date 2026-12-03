// Pure helpers for the Returns row, Compare chart and Upcoming list.
// Missing or malformed data becomes "—" or an explicit empty result, never a zero.

export type ReturnsData = { symbol?: string; as_of?: string | null; last?: number | null; returns?: Record<string, number | null> | null };
export type CompareData = { days?: number; series?: { symbol?: string; points?: { date?: string; value?: number | null }[] }[] };
export type UpcomingData = { days?: number; items?: { date?: string; symbol?: string | null; title?: string; kind?: string }[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const ISO = /^(\d{4})-(\d{2})-(\d{2})/;
const dayNumber = (d: string) => { const m = ISO.exec(d); return m ? Date.UTC(+m[1], +m[2] - 1, +m[3]) / 86400000 : null; };
// UTC avoids a one-day shift in zones behind UTC.
const shortDate = (d: string) => { const n = dayNumber(d); return n === null ? d : new Date(n * 86400000).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' }); };
export const signedPercent = (v: unknown) => num(v) ? `${v > 0 ? '+' : ''}${v.toFixed(2)}%` : '—';

export const RETURN_KEYS = [['1w', '1W'], ['1m', '1M'], ['3m', '3M'], ['ytd', 'YTD'], ['1y', '1Y']] as const;
export function returnsView(data: ReturnsData | null | undefined) {
  if (!data || !data.returns || typeof data.returns !== 'object') return null;
  const r = data.returns;
  return {
    asOf: typeof data.as_of === 'string' && data.as_of ? shortDate(data.as_of) : '',
    chips: RETURN_KEYS.map(([key, label]) => {
      const v = r[key];
      return { key, label, text: signedPercent(v), tone: num(v) ? (v > 0 ? 'up' : v < 0 ? 'down' : 'flat') : 'none' };
    }),
  };
}

export const COMPARE_DAYS = [30, 90, 180, 365] as const;
export const COMPARE_KEY = 'folio-compare-symbols';
export const MAX_GAP_DAYS = 5;

/** Saved selection, limited to symbols the user still follows, at most five. */
export function savedSelection(raw: string | null, known: string[]): string[] {
  let list: unknown;
  try { list = JSON.parse(raw ?? 'null'); } catch { list = null; }
  if (!Array.isArray(list)) return [];
  return [...new Set(list.filter((s): s is string => typeof s === 'string' && known.includes(s)))].slice(0, 5);
}

export function toggleSymbol(selected: string[], symbol: string): string[] {
  if (selected.includes(symbol)) return selected.filter(s => s !== symbol);
  return selected.length >= 5 ? selected : [...selected, symbol];
}

/** Chart geometry in a W x H box. Each series becomes one or more path segments; a gap over five days starts a new one. */
export function compareView(data: CompareData | null | undefined, W = 600, H = 220) {
  if (!data || !Array.isArray(data.series)) return null;
  const series = data.series.filter(s => s && typeof s.symbol === 'string' && s.symbol).map(s => ({
    symbol: s.symbol as string,
    points: (Array.isArray(s.points) ? s.points : [])
      .map(p => ({ day: typeof p?.date === 'string' ? dayNumber(p.date) : null, date: p?.date as string, value: p?.value }))
      .filter((p): p is { day: number; date: string; value: number } => p.day !== null && num(p.value))
      .sort((a, b) => a.day - b.day),
  }));
  const all = series.flatMap(s => s.points);
  if (!all.length) return { lines: [], baseline: null, empty: series.map(s => s.symbol) };
  const days = all.map(p => p.day), values = [100, ...all.map(p => p.value)];
  const d0 = Math.min(...days), d1 = Math.max(...days), v0 = Math.min(...values), v1 = Math.max(...values);
  const x = (d: number) => d1 === d0 ? W / 2 : ((d - d0) / (d1 - d0)) * W;
  const y = (v: number) => v1 === v0 ? H / 2 : H - ((v - v0) / (v1 - v0)) * H;
  const fmt = (n: number) => n.toFixed(1);
  const lines = series.filter(s => s.points.length).map((s, i) => {
    const segments: string[] = [];
    let cur = '';
    s.points.forEach((p, k) => {
      const start = k === 0 || p.day - s.points[k - 1].day > MAX_GAP_DAYS;
      if (start && cur) { segments.push(cur); cur = ''; }
      cur += `${start ? 'M' : 'L'}${fmt(x(p.day))},${fmt(y(p.value))}`;
    });
    segments.push(cur);
    const lastPoint = s.points[s.points.length - 1];
    return { symbol: s.symbol, index: i % 5, segments, last: lastPoint.value.toFixed(1), lastDate: shortDate(lastPoint.date) };
  });
  return { lines, baseline: fmt(y(100)), empty: series.filter(s => !s.points.length).map(s => s.symbol) };
}

export function upcomingView(data: UpcomingData | null | undefined) {
  if (!data || !Array.isArray(data.items)) return null;
  return data.items.filter(i => i && typeof i.date === 'string' && dayNumber(i.date) !== null)
    .map(i => ({
      date: i.date as string, label: shortDate(i.date as string),
      symbol: typeof i.symbol === 'string' && i.symbol ? i.symbol : '—',
      title: typeof i.title === 'string' && i.title ? i.title : '—', kind: typeof i.kind === 'string' ? i.kind : '',
    }))
    .sort((a, b) => a.date.localeCompare(b.date));
}
