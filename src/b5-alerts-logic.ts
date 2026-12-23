// Pure helpers for the B5 alerts hub (GET /api/alerts/b5 plus the saved alert list). Counts only; no interpretation.
import type { Alert } from './types.ts';

export type B5Alerts = {
  days: number; created: string[]; repeats: { symbol: string; kind: string; count: number; latest_at: string }[];
  unread: { count: number; oldest_at: string | null }; read_minutes: { count: number; median: number | null };
  quiet_rules: { id: string; text: string }[] | null; note: string;
};
export const isB5Alerts = (d: unknown): d is B5Alerts => !!d && typeof d === 'object' && Array.isArray((d as B5Alerts).created) && Array.isArray((d as B5Alerts).repeats);

const parts = (timeZone: string) => {
  try { return new Intl.DateTimeFormat('en-US', { timeZone, hourCycle: 'h23', hour: '2-digit', weekday: 'short' }); }
  catch { return new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', hourCycle: 'h23', hour: '2-digit', weekday: 'short' }); } // shortcut: bad zone name falls back to UTC
};
export const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

/** Alerts per hour (0-23) and per weekday (Mon-Sun) in the given zone. Unreadable timestamps are skipped and counted. */
export function whenAlertsArrive(created: string[], timeZone: string): { hours: number[]; weekdays: number[]; skipped: number } {
  const fmt = parts(timeZone), hours = Array(24).fill(0), weekdays = Array(7).fill(0);
  let skipped = 0;
  for (const c of created) {
    const t = Date.parse(c);
    if (Number.isNaN(t)) { skipped++; continue; }
    const p = Object.fromEntries(fmt.formatToParts(t).map(x => [x.type, x.value]));
    hours[Number(p.hour) % 24]++;
    weekdays[WEEKDAYS.indexOf(p.weekday)]++;
  }
  return { hours, weekdays, skipped };
}

/** "45 minutes", "3 hours", "2 days"; "—" when unknown. */
export function durationText(minutes: number | null | undefined): string {
  if (minutes == null || !Number.isFinite(minutes) || minutes < 0) return '—';
  if (minutes < 1) return 'under a minute';
  for (const [size, unit] of [[1440, 'day'], [60, 'hour'], [1, 'minute']] as const)
    if (minutes >= size) { const n = Math.floor(minutes / size); return `${n} ${unit}${n === 1 ? '' : 's'}`; }
  return '—';
}

/** Age of the oldest unread alert at `now`, in words. */
export const unreadAge = (oldest: string | null, now: number) => { const t = oldest ? Date.parse(oldest) : NaN; return Number.isNaN(t) ? '—' : durationText(Math.max(0, (now - t) / 60_000)); };

/** Tickers with unread alerts that are not snoozed at `now`, most first, with the ids to snooze. */
export function snoozeTargets(alerts: Alert[], now: number): { symbol: string; ids: string[] }[] {
  const by = new Map<string, string[]>();
  for (const a of alerts) {
    const symbol = (a.symbol || '').trim().toUpperCase();
    if (!symbol || symbol === 'MACRO' || a.read_at || (a.snoozed_until && Date.parse(a.snoozed_until) > now)) continue;
    by.set(symbol, [...(by.get(symbol) ?? []), a.id]);
  }
  return [...by].map(([symbol, ids]) => ({ symbol, ids: ids.slice(0, 500) })).sort((a, b) => b.ids.length - a.ids.length || a.symbol.localeCompare(b.symbol));
}
