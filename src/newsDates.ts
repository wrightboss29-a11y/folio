// Saved dates come as ISO timestamps or as bare dates ("2026-06-01", e.g. SEC filings). A bare date has no time:
// new Date('2026-06-01') is UTC midnight, which shows as the previous evening in American zones.
const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;

export const isDateOnly = (value: string | null | undefined): boolean => DATE_ONLY.test(String(value ?? '').trim());

/** "Jun 1, 2026 · date only" for bare dates; date and time in the reader's zone otherwise; "Date unavailable" when unparseable. */
export function savedDateLabel(value: string | null | undefined, timeZone?: string): string {
  const text = String(value ?? '').trim();
  const date = new Date(text);
  if (!text || !Number.isFinite(date.getTime())) return 'Date unavailable';
  if (DATE_ONLY.test(text)) return date.toLocaleDateString('en-US', { timeZone: 'UTC', year: 'numeric', month: 'short', day: 'numeric' }) + ' · date only';
  try { return date.toLocaleString('en-US', { timeZone, dateStyle: 'medium', timeStyle: 'short' }); }
  catch { return date.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' }); }
}

/** Newest first by actual instant; string order breaks when offsets differ ("…T23:00-04:00" vs "…T01:00Z"). Unparseable last. */
export function newestFirst(left: string, right: string): number {
  const a = Date.parse(left), b = Date.parse(right);
  return (Number.isFinite(b) ? b : -Infinity) - (Number.isFinite(a) ? a : -Infinity) || 0;
}
