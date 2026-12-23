import type { Alert } from './types.ts';
import { ALERT_FILTERS, filterAlerts, type AlertFilter } from './alertFilters.ts';

export type SnoozePreset = 'hour' | 'open' | 'week';
export const SNOOZE_PRESETS: { value: SnoozePreset; label: string }[] = [
  { value: 'hour', label: '1 hour' }, { value: 'open', label: 'Until next market open' }, { value: 'week', label: '1 week' },
];

const etParts = (ms: number) => {
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hourCycle: 'h23', weekday: 'short', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }).formatToParts(ms).map(x => [x.type, x.value]));
  return { weekday: p.weekday, date: `${p.year}-${p.month}-${p.day}`, time: `${p.hour}:${p.minute}` };
};

/** Next weekday 9:30 a.m. New York time after `now`. shortcut: market holidays are not known here; snooze again if needed. */
export function nextMarketOpen(now = Date.now()): number {
  for (let day = 0; day <= 8; day++) {
    for (const utcHour of [13, 14]) { // 9:30 ET is 13:30 UTC in summer time, 14:30 in winter time
      const probe = new Date(now + day * 86_400_000);
      const candidate = Date.UTC(probe.getUTCFullYear(), probe.getUTCMonth(), probe.getUTCDate(), utcHour, 30);
      const et = etParts(candidate);
      if (et.time === '09:30' && !['Sat', 'Sun'].includes(et.weekday) && candidate > now) return candidate;
    }
  }
  return now + 86_400_000;
}

/** Hours the service should snooze for; the service accepts 0.01 to 720. */
export function snoozeHours(preset: SnoozePreset, now = Date.now()): number {
  if (preset === 'week') return 168;
  if (preset === 'open') return Math.max(0.01, Math.min(720, (nextMarketOpen(now) - now) / 3_600_000));
  return 1;
}

const neutralise = (value: string) => /^[=+\-@\t\r]/.test(value) ? "'" + value : value;
const cell = (value: string | null | undefined) => '"' + neutralise(value ?? '').replace(/"/g, '""') + '"';

/** The alerts as shown, nothing derived. A leading = + - @ is prefixed with an apostrophe so spreadsheets do not run it. */
export function alertsToCsv(alerts: Alert[]): string {
  const header = ['Symbol', 'Type', 'Title', 'Details', 'Created', 'Read', 'Snoozed until', 'Source link'];
  const rows = alerts.map(a => [a.symbol, a.kind, a.title, a.body, a.created_at, a.read_at, a.snoozed_until, a.url].map(cell).join(','));
  return [header.map(cell).join(','), ...rows].join('\r\n') + '\r\n';
}

/** Unread alerts per filter, so the filter list can show where unread items are. */
export function unreadByFilter(alerts: Alert[], now = Date.now()): Record<AlertFilter, number> {
  // A snoozed alert is hidden until it wakes, as in the app's unread badge, so it is not counted here either.
  const unread = alerts.filter(alert => !alert.read_at && !(alert.snoozed_until && Date.parse(alert.snoozed_until) > now));
  return Object.fromEntries(ALERT_FILTERS.map(option => [option.value, filterAlerts(unread, option.value).length])) as Record<AlertFilter, number>;
}

/** Calendar day of each alert in the viewer's time zone, newest day first, order within a day kept. */
export function groupAlertsByDay(alerts: Alert[], timeZone?: string): { day: string; alerts: Alert[] }[] {
  const format = new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' });
  const groups: { day: string; alerts: Alert[] }[] = [];
  for (const alert of alerts) {
    const parsed = Date.parse(alert.created_at);
    const day = Number.isNaN(parsed) ? 'Unknown date' : format.format(parsed);
    const last = groups[groups.length - 1];
    if (last && last.day === day) last.alerts.push(alert); else groups.push({ day, alerts: [alert] });
  }
  return groups;
}

/** j/k selection: stays inside the list, starts at the first alert. */
export function moveSelection(ids: string[], current: string | null, step: 1 | -1): string | null {
  if (!ids.length) return null;
  const at = current ? ids.indexOf(current) : -1;
  if (at < 0) return ids[step === 1 ? 0 : ids.length - 1];
  return ids[Math.min(ids.length - 1, Math.max(0, at + step))];
}

export const isTypingTarget = (target: EventTarget | null) => {
  const el = target as { tagName?: string; isContentEditable?: boolean } | null;
  return !!el && (el.isContentEditable === true || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName ?? ''));
};

export type PushTestReport = { queued: boolean; delivered: boolean; blockers: string[] };
/** Says what the service knows: the test alert is queued, and push delivery is never confirmed here. */
export function pushTestMessage(report: Partial<PushTestReport> | null | undefined): string {
  if (!report || !report.queued) return 'The service did not confirm that a test alert was created.';
  const base = 'Test alert created in your inbox.';
  return report.blockers?.length ? `${base} Push will not be sent yet: ${report.blockers.join(' ')}` : `${base} A push is queued for your registered devices; delivery is not confirmed, so check this device.`;
}

/** Open or close one day's alerts in the inbox. Returns a new set. */
export function toggleDay(collapsed: ReadonlySet<string>, day: string): Set<string> {
  const next = new Set(collapsed);
  if (!next.delete(day)) next.add(day);
  return next;
}

/** Alert ids on screen, in order: alerts under a collapsed day are skipped so j/k never land on a hidden one. */
export function visibleAlertIds(groups: { day: string; alerts: Alert[] }[], collapsed: ReadonlySet<string>): string[] {
  return groups.filter(group => !collapsed.has(group.day)).flatMap(group => group.alerts.map(alert => alert.id));
}

/** Hours until 9:00 a.m. device time on a YYYY-MM-DD date, for "snooze until". Null for a bad, past or over-30-day date (the service accepts at most 720 hours). */
export function snoozeHoursUntilDate(dateText: string, now = Date.now()): number | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateText);
  if (!match) return null;
  const [year, month, day] = [Number(match[1]), Number(match[2]), Number(match[3])];
  const target = new Date(year, month - 1, day, 9, 0, 0, 0);
  if (target.getFullYear() !== year || target.getMonth() !== month - 1 || target.getDate() !== day) return null;
  const hours = (target.getTime() - now) / 3_600_000;
  return hours >= 0.01 && hours <= 720 ? hours : null;
}

/** YYYY-MM-DD in device time, the format a date input uses. */
export function dateInputValue(ms: number): string {
  const date = new Date(ms);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
}
