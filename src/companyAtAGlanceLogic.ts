import type { Alert, EventItem, Rule } from './types';
import { isUpcomingCalendarEvent } from './calendarFilters.ts';
import { countdownLabel } from './eventCountdownLogic.ts';
import { calendarEventDateKey } from './calendar.ts';

export const GLANCE_MAX_DATES = 5;
export const GLANCE_MAX_ALERTS = 5;

export type GlanceDate = { event: EventItem; countdown: string | null };
export type CompanyGlance = {
  dates: GlanceDate[];
  moreDates: number;
  alerts: Alert[];
  alertCount: number;
  unreadAlerts: number;
  ruleCount: number;
  enabledRules: number;
};

/** Everything comes from rows already loaded; `now` is passed in so results never depend on the clock or machine zone. */
export function companyGlance(symbol: string, groups: string[], events: EventItem[], alerts: Alert[], rules: Rule[], now: Date, timezone: string): CompanyGlance {
  const upcoming = events
    .filter(event => event.symbol === symbol && isUpcomingCalendarEvent(event, now, timezone))
    .sort((a, b) => calendarEventDateKey(a, timezone).localeCompare(calendarEventDateKey(b, timezone)) || Date.parse(a.occurs_at!) - Date.parse(b.occurs_at!) || a.id.localeCompare(b.id));
  const mine = alerts.filter(alert => alert.symbol === symbol).sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at) || b.id.localeCompare(a.id));
  const applicable = rules.filter(rule => rule.target === symbol || rule.target_type === 'all' || rule.target_type === 'group' && groups.includes(rule.target));
  return {
    dates: upcoming.slice(0, GLANCE_MAX_DATES).map(event => ({ event, countdown: countdownLabel(event.occurs_at, now, timezone) })),
    moreDates: Math.max(0, upcoming.length - GLANCE_MAX_DATES),
    alerts: mine.slice(0, GLANCE_MAX_ALERTS),
    alertCount: mine.length,
    unreadAlerts: mine.filter(alert => !alert.read_at).length,
    ruleCount: applicable.length,
    enabledRules: applicable.filter(rule => rule.enabled).length,
  };
}

export const plural = (n: number, one: string, many = one + 's') => `${n} ${n === 1 ? one : many}`;
