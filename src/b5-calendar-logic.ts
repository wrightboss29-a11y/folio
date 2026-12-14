// Pure helpers for the Batch 5 calendar hub: plain-text agenda and CSV of saved dated events.
import { calendarEventDateKey, formatEventDate, isDateOnlyEvent } from './calendar.ts';
import type { EventItem } from './types';

/** Events whose local calendar day is from `todayKey` through `days` days later, in date order, grouped by day. */
export function agendaDays(events: EventItem[], todayKey: string, days: number, timezone: string): { day: string; events: EventItem[] }[] {
  const end = new Date(`${todayKey}T00:00:00Z`); end.setUTCDate(end.getUTCDate() + days);
  const endKey = end.toISOString().slice(0, 10), byDay = new Map<string, EventItem[]>();
  for (const event of events) {
    if (!event.occurs_at || !Number.isFinite(Date.parse(event.occurs_at))) continue;
    const key = calendarEventDateKey(event, timezone);
    if (key < todayKey || key > endKey) continue;
    byDay.set(key, [...(byDay.get(key) || []), event]);
  }
  return [...byDay.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([day, list]) => ({ day, events: list.sort((a, b) => Date.parse(a.occurs_at!) - Date.parse(b.occurs_at!)) }));
}

export function agendaText(groups: { day: string; events: EventItem[] }[], timezone: string): string {
  if (!groups.length) return 'No saved dated events in this window.';
  return groups.map(({ day, events }) => [day, ...events.map(e => `  - ${e.symbol === 'MACRO' ? 'U.S. data' : e.symbol}: ${e.title} (${formatEventDate(e, new Date(e.occurs_at!), timezone)}; source: ${e.source})`)].join('\n')).join('\n\n') + '\n';
}

const cell = (value: string) => {
  const text = /^[\s\u0000-\u001f]*[=+\-@]/.test(value) ? `'${value}` : value; // keep spreadsheets from running a formula
  return `"${text.replaceAll('"', '""')}"`;
};

export function eventsCsv(events: EventItem[], timezone: string): string {
  const rows = [['Date', 'Time', 'Symbol', 'Kind', 'Title', 'Source', 'URL']];
  for (const e of events) {
    if (!e.occurs_at || !Number.isFinite(Date.parse(e.occurs_at))) continue;
    const time = isDateOnlyEvent(e) ? 'date only' : new Date(e.occurs_at).toLocaleTimeString('en-US', { timeZone: timezone, hour: 'numeric', minute: '2-digit' });
    rows.push([calendarEventDateKey(e, timezone), time, e.symbol, e.kind, e.title, e.source, e.url]);
  }
  return '﻿' + rows.map(r => r.map(cell).join(',')).join('\r\n') + '\r\n';
}
