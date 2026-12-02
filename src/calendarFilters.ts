import type { EventItem, Instrument } from './types';
import { calendarCategory, calendarEventDateKey, dateKeyInTimeZone, isDateOnlyEvent, type CalendarCategory } from './calendar.ts';

export type CalendarPreferences = {
  scope: 'all' | 'owned' | 'core' | 'group' | 'company';
  group: string;
  company: string;
  includeMarket: boolean;
  majorOnly: boolean;
  query: string;
  view: 'month' | 'agenda';
  agendaIncludePast: boolean;
};

export const defaultCalendarPreferences: CalendarPreferences = {
  scope: 'all', group: '', company: '', includeMarket: true, majorOnly: false, query: '', view: 'month', agendaIncludePast: false,
};

export function readCalendarPreferences(value: unknown): CalendarPreferences {
  const saved = value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : {};
  return {
    scope: ['all', 'owned', 'core', 'group', 'company'].includes(String(saved.scope)) ? saved.scope as CalendarPreferences['scope'] : 'all',
    group: typeof saved.group === 'string' ? saved.group.slice(0, 180) : '',
    company: typeof saved.company === 'string' ? saved.company.slice(0, 32) : '',
    includeMarket: typeof saved.includeMarket === 'boolean' ? saved.includeMarket : true,
    majorOnly: typeof saved.majorOnly === 'boolean' ? saved.majorOnly : false,
    query: typeof saved.query === 'string' ? saved.query.slice(0, 200) : '',
    view: saved.view === 'agenda' ? 'agenda' : 'month',
    agendaIncludePast: typeof saved.agendaIncludePast === 'boolean' ? saved.agendaIncludePast : false,
  };
}

/** A transparent title-based shortcut for the larger dates in a mixed calendar. */
export function isMajorCalendarEvent(event: EventItem): boolean {
  if (event.kind === 'earnings' || event.source === 'Federal Reserve FOMC Calendar' || event.id.startsWith('featured:')) return true;
  const title = event.title || '';
  if (event.kind === 'macro') return /\b(CPI|consumer price index|PCE|personal consumption expenditures|personal income and outlays|GDP|gross domestic product|nonfarm payrolls?|employment report|employment situation|jobs report|unemployment rate|FOMC|federal funds rate|interest rate decision|inflation|retail sales|producer price index|PPI|JOLTS|initial jobless claims)\b/i.test(title);
  if (event.kind === 'company') return /\b(earnings|quarterly results|financial results|guidance|investor day|capital markets day|merger|acquisition|definitive agreement|contract award|clinical trial|phase (?:2|3)|FDA decision|product launch|shareholder meeting|dividend|stock split|capacity expansion|data center)\b/i.test(title);
  return false;
}

export function isUpcomingCalendarEvent(event: EventItem, moment = new Date(), timezone = 'America/New_York'): boolean {
  if (!event.occurs_at) return false;
  const starts = new Date(event.occurs_at);
  if (!Number.isFinite(starts.getTime())) return false;
  return isDateOnlyEvent(event) ? calendarEventDateKey(event, timezone) >= dateKeyInTimeZone(moment, timezone) : starts >= moment;
}

/** A saved ownership snapshot is never used as an entered current position. */
export function filterCalendarEvents(events: EventItem[], instruments: Instrument[], preferences: CalendarPreferences, categories: CalendarCategory[], timezone = 'America/New_York'): EventItem[] {
  const companies = instruments.filter(item => item.verified && item.status === 'watching').filter(item => {
    if (preferences.scope === 'owned') return !!item.position && item.position.quantity > 0;
    if (preferences.scope === 'core') return ['reported_core', 'reported_tactical'].includes(item.tracking?.role || '');
    if (preferences.scope === 'group') return item.groups.includes(preferences.group);
    if (preferences.scope === 'company') return item.symbol === preferences.company;
    return true;
  });
  const symbols = new Set(companies.flatMap(item => [item.symbol, ...(item.tracking?.underlying ? [item.tracking.underlying] : [])]));
  const names = new Map(instruments.map(item => [item.symbol, item.name]));
  const query = preferences.query.trim().toLocaleLowerCase();
  return events.filter(event => {
    if (!event.occurs_at || !Number.isFinite(Date.parse(event.occurs_at))) return false;
    const category = calendarCategory(event);
    if (!categories.includes(category)) return false;
    if (preferences.majorOnly && !isMajorCalendarEvent(event)) return false;
    const market = event.symbol === 'MARKET' || event.symbol === 'MACRO' || category === 'economic' || category === 'fed';
    if (market ? !preferences.includeMarket : preferences.scope !== 'all' && !symbols.has(event.symbol)) return false;
    return !query || [event.symbol, names.get(event.symbol), event.title, event.summary, event.source].join(' ').toLocaleLowerCase().includes(query);
  }).sort((a, b) => calendarEventDateKey(a, timezone).localeCompare(calendarEventDateKey(b, timezone)) || (isDateOnlyEvent(a) === isDateOnlyEvent(b) ? Date.parse(a.occurs_at!) - Date.parse(b.occurs_at!) : isDateOnlyEvent(a) ? -1 : 1) || a.id.localeCompare(b.id));
}
