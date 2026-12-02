// Arrow-key movement for the month grid (weeks start on Monday). Keys are 'YYYY-MM-DD'.
const toUtc = (key: string) => { const [y, m, d] = key.split('-').map(Number); return new Date(Date.UTC(y, m - 1, d)); };
const toKey = (date: Date) => date.toISOString().slice(0, 10);

export function moveCalendarDay(key: string, pressed: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(key)) return null;
  const date = toUtc(key);
  const weekday = (date.getUTCDay() + 6) % 7; // Monday = 0
  const days: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7, Home: -weekday, End: 6 - weekday };
  if (pressed in days) { date.setUTCDate(date.getUTCDate() + days[pressed]); return toKey(date); }
  if (pressed === 'PageUp' || pressed === 'PageDown') {
    const step = pressed === 'PageUp' ? -1 : 1;
    const target = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() + step, 1));
    const last = new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)).getUTCDate();
    target.setUTCDate(Math.min(date.getUTCDate(), last)); // Jan 31 -> Feb 28/29
    return toKey(target);
  }
  return null;
}
