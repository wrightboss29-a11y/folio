// "In 3 days" chips for saved, dated events. Counts calendar days in the user's chosen time zone; says nothing for past or distant dates.
export const COUNTDOWN_MAX_DAYS = 45;

const dayNumber = (instant: Date, timeZone: string): number => {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(instant).map(part => [part.type, part.value]));
  return Date.UTC(Number(parts.year), Number(parts.month) - 1, Number(parts.day)) / 86_400_000;
};

/** Whole calendar days from `now` to `occursAt` in `timeZone`; null for an unparseable date or an unknown time zone. */
export function daysUntil(occursAt: string | null | undefined, now: Date, timeZone: string, dateKey?: string): number | null {
  // A date-only event (FOMC, BLS) has a calendar date of its own; count to that date, not to its midnight instant.
  const key = dateKey && /^\d{4}-\d{2}-\d{2}$/.exec(dateKey);
  if (key) { try { return Date.UTC(Number(dateKey.slice(0, 4)), Number(dateKey.slice(5, 7)) - 1, Number(dateKey.slice(8, 10))) / 86_400_000 - dayNumber(now, timeZone); } catch { return null; } }
  const when = occursAt ? new Date(occursAt) : null;
  if (!when || Number.isNaN(when.getTime())) return null;
  try { return dayNumber(when, timeZone) - dayNumber(now, timeZone); } catch { return null; }
}

export function countdownLabel(occursAt: string | null | undefined, now: Date, timeZone: string, dateKey?: string): string | null {
  const days = daysUntil(occursAt, now, timeZone, dateKey);
  if (days == null || days < 0 || days > COUNTDOWN_MAX_DAYS) return null;
  return days === 0 ? 'Today' : days === 1 ? 'Tomorrow' : `In ${days} days`;
}
