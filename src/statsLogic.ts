// Counts for the Stats page. Pure so node can test it.
export type StatAlert = { symbol: string; kind: string; created_at: string; read_at: string | null };
export type Bar = { label: string; count: number };
export const STATS_DAYS = 30;
export const ALERT_CAP = 500; // the service sends only the latest 500 alerts

export function alertStats(alerts: StatAlert[], now: Date, timeZone: string) {
  const fmt = new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' });
  const today = Date.parse(fmt.format(now));
  const days = Array.from({ length: STATS_DAYS }, (_, i) => ({ label: new Date(today - (STATS_DAYS - 1 - i) * 86400000).toISOString().slice(0, 10), count: 0 }));
  const byDay = new Map(days.map(d => [d.label, d]));
  const kinds = new Map<string, number>(), symbols = new Map<string, number>();
  let total = 0, unread = 0;
  for (const a of alerts) {
    const when = new Date(a.created_at);
    const day = Number.isNaN(when.getTime()) ? undefined : byDay.get(fmt.format(when));
    if (!day) continue;
    day.count++; total++;
    if (!a.read_at) unread++;
    kinds.set(a.kind, (kinds.get(a.kind) || 0) + 1);
    if (a.symbol && a.symbol !== 'MACRO') symbols.set(a.symbol, (symbols.get(a.symbol) || 0) + 1);
  }
  const top = (m: Map<string, number>): Bar[] => [...m].map(([label, count]) => ({ label, count })).sort((a, b) => b.count - a.count || a.label.localeCompare(b.label)).slice(0, 8);
  // A full list whose oldest entry is inside the window means older alerts were cut off.
  const partial = alerts.length >= ALERT_CAP && alerts.every(a => { const when = new Date(a.created_at); return Number.isNaN(when.getTime()) || byDay.has(fmt.format(when)); });
  return { days, total, unread, kinds: top(kinds), symbols: top(symbols), partial };
}
