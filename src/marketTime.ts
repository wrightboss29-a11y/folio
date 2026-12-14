// "Dec 2, 3:45 PM" in the user's time zone. The formatter is built once per zone: building one per call is slow on long news and alert lists.
const formatters = new Map<string, Intl.DateTimeFormat>();
const timeFormatters = new Map<string, Intl.DateTimeFormat>();

/** "3:45 PM" in the given zone; an unknown zone name falls back to the device's zone instead of breaking the panel. */
export function formatShortTime(stamp: string, timeZone: string): string {
  const date = new Date(stamp);
  if (!Number.isFinite(date.getTime())) return 'Time unavailable';
  try {
    let format = timeFormatters.get(timeZone);
    if (!format) { format = new Intl.DateTimeFormat('en-US', { timeZone, hour: 'numeric', minute: '2-digit' }); timeFormatters.set(timeZone, format); }
    return format.format(date);
  } catch {
    return date.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
  }
}

export function formatShortDateTime(stamp: string, timeZone: string): string {
  const date = new Date(stamp);
  if (!Number.isFinite(date.getTime())) return 'Time unavailable';
  try {
    let format = formatters.get(timeZone);
    if (!format) { format = new Intl.DateTimeFormat('en-US', { timeZone, month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }); formatters.set(timeZone, format); }
    return format.format(date);
  } catch {
    // An unknown time zone name: show the time in the device's zone rather than failing the whole screen.
    return date.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
  }
}
