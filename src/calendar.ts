import type { EventItem } from './types';

export const calendarCategories = [
  { id: 'earnings', label: 'Earnings' },
  { id: 'company', label: 'Company events' },
  { id: 'economic', label: 'Economic releases' },
  { id: 'fed', label: 'Fed meetings' },
  { id: 'other', label: 'Other dates' },
] as const;

export type CalendarCategory = typeof calendarCategories[number]['id'];

export function calendarCategory(event: EventItem): CalendarCategory {
  if (event.source === 'Federal Reserve FOMC Calendar') return 'fed';
  if (event.kind === 'earnings') return 'earnings';
  if (event.kind === 'company') return 'company';
  if (event.kind === 'macro') return 'economic';
  return 'other';
}

/** FOMC calendar entries contain a meeting date, not a scheduled decision time. */
export function isDateOnlyEvent(event: EventItem): boolean {
  return event.source === 'Federal Reserve FOMC Calendar' || event.source.endsWith(' (date only)');
}

export function dateKeyInTimeZone(date: Date, timezone: string): string {
  const parts = new Intl.DateTimeFormat('en-US', { timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(date);
  const part = (name: string) => parts.find(item => item.type === name)?.value || '';
  return `${part('year')}-${part('month')}-${part('day')}`;
}

export function calendarEventDateKey(event: EventItem, timezone = 'America/New_York'): string {
  const date = new Date(event.occurs_at!);
  if (!isDateOnlyEvent(event)) return dateKeyInTimeZone(date, timezone);
  const fixedSourceDate = event.source === 'Federal Reserve FOMC Calendar'
    || event.source.startsWith('BLS Economic Release Calendar') || event.id.startsWith('featured:');
  const sourceZone = fixedSourceDate ? 'America/New_York' : timezone;
  return dateKeyInTimeZone(date, sourceZone);
}

export function calendarEventDisplayDate(event: EventItem, timezone = 'America/New_York'): Date {
  return isDateOnlyEvent(event) ? new Date(`${calendarEventDateKey(event, timezone)}T12:00:00`) : new Date(event.occurs_at!);
}

export function isCalendarEventInWindow(event: EventItem, moment: Date, end: Date, timezone = 'America/New_York'): boolean {
  if (!event.occurs_at || !Number.isFinite(Date.parse(event.occurs_at))) return false;
  if (isDateOnlyEvent(event)) {
    const day = calendarEventDateKey(event, timezone);
    return day >= dateKeyInTimeZone(moment, timezone) && day <= dateKeyInTimeZone(end, timezone);
  }
  const start = new Date(event.occurs_at);
  return start >= moment && start <= end;
}

export function formatEventDate(event: EventItem, date: Date, timezone = 'America/New_York'): string {
  const options: Intl.DateTimeFormatOptions = { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' };
  if (!isDateOnlyEvent(event)) {
    options.hour = 'numeric';
    options.minute = '2-digit';
    options.timeZone = timezone;
  }
  return (isDateOnlyEvent(event) ? calendarEventDisplayDate(event, timezone) : date).toLocaleString('en-US', options) + (isDateOnlyEvent(event) ? ' · date only' : '');
}

export function formatEventTime(event: EventItem, date: Date, timezone = 'America/New_York'): string {
  return isDateOnlyEvent(event)
    ? 'Date only'
    : date.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone: timezone });
}

export function calendarDateKey(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}

/** Returns whole Monday-first weeks covering the month, using local calendar dates. */
export function monthGridDays(month: Date): Date[] {
  const first = new Date(month.getFullYear(), month.getMonth(), 1);
  const mondayOffset = (first.getDay() + 6) % 7;
  const start = new Date(first.getFullYear(), first.getMonth(), 1 - mondayOffset);
  const last = new Date(month.getFullYear(), month.getMonth() + 1, 0);
  const sundayOffset = (7 - ((last.getDay() + 6) % 7) - 1);
  const count = mondayOffset + last.getDate() + sundayOffset;
  return Array.from({ length: count }, (_, index) => new Date(start.getFullYear(), start.getMonth(), start.getDate() + index));
}

function icsEscape(value: string): string {
  return value.replace(/\\/g, '\\\\').replace(/\r\n|\r|\n/g, '\\n').replace(/;/g, '\\;').replace(/,/g, '\\,');
}

const utf8 = new TextEncoder();

function icsLine(value: string): string {
  const chunks: string[] = [];
  let line = '';
  let bytes = 0;
  for (const character of value) {
    const size = utf8.encode(character).length;
    if (bytes + size > 73) {
      chunks.push(line);
      line = ' ';
      bytes = 1;
    }
    line += character;
    bytes += size;
  }
  chunks.push(line);
  return chunks.join('\r\n');
}

function icsUtc(date: Date): string {
  return date.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z');
}

/** Build an importable calendar for upcoming, source-linked events in the next year. */
export function buildCalendarIcs(events: EventItem[], moment = new Date(), timezone = 'America/New_York'): string {
  const end = new Date(moment);
  end.setFullYear(end.getFullYear() + 1);
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Folio//Market Calendar//EN',
    'X-WR-CALNAME:Folio Market Calendar',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
  ];
  for (const event of events) {
    if (!event.occurs_at) continue;
    const starts = new Date(event.occurs_at);
    if (!Number.isFinite(starts.getTime())) continue;
    const id = event.id.replace(/[^A-Za-z0-9.-]/g, '-').slice(0, 180) || 'event';
    const isDateOnly = isDateOnlyEvent(event);
    if (!isCalendarEventInWindow(event, moment, end, timezone)) continue;
    lines.push('BEGIN:VEVENT', `UID:${id}@folio.local`, `DTSTAMP:${icsUtc(moment)}`, 'TRANSP:TRANSPARENT');
    if (isDateOnly) {
      const day = calendarEventDateKey(event, timezone);
      const nextDay = new Date(`${day}T00:00:00Z`); nextDay.setUTCDate(nextDay.getUTCDate() + 1);
      lines.push(`DTSTART;VALUE=DATE:${day.replace(/-/g, '')}`, `DTEND;VALUE=DATE:${nextDay.toISOString().slice(0, 10).replace(/-/g, '')}`);
    } else {
      lines.push(`DTSTART:${icsUtc(starts)}`);
    }
    lines.push(`SUMMARY:${icsEscape(event.title)}`);
    const description = [event.summary, `Source: ${event.source}`, event.url].filter(Boolean).join('\n');
    if (description) lines.push(`DESCRIPTION:${icsEscape(description)}`);
    if (/^https:\/\//i.test(event.url)) lines.push(`URL:${event.url.replace(/[\r\n]/g, '')}`);
    lines.push(`CATEGORIES:${icsEscape(calendarCategories.find(category => category.id === calendarCategory(event))?.label || 'Other dates')}`);
    lines.push('END:VEVENT');
  }
  lines.push('END:VCALENDAR');
  return lines.map(icsLine).join('\r\n') + '\r\n';
}
