import type { EventItem, Instrument } from './types';
import { isUpcomingCalendarEvent } from './calendarFilters.ts';

export type DateGaps = { watched: number; missing: Instrument[] };

/** Verified, watching companies with no saved upcoming event of their own. Sold, archived and unverified rows are left out. */
export function eventDateGaps(instruments: Instrument[], events: EventItem[], now: Date, timezone: string): DateGaps {
  const watched = instruments.filter(item => item.verified && item.status === 'watching');
  const dated = new Set(events.filter(event => isUpcomingCalendarEvent(event, now, timezone)).map(event => event.symbol));
  return { watched: watched.length, missing: watched.filter(item => !dated.has(item.symbol)).sort((a, b) => a.symbol.localeCompare(b.symbol)) };
}
