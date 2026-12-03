// "Dec 2, 3:45 PM" in the user's time zone. The formatter is built once per zone: building one per call is slow on long news and alert lists.
const formatters = new Map<string, Intl.DateTimeFormat>();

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
