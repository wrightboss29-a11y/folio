// Per-publisher story counts by day, from the stories already loaded. Nothing is estimated for days outside the loaded stories.
type Dated = { source: string; published_at: string };

const publisherNames = (source: string) => {
  const names = [...new Set((source || '').split(' · ').map(name => name.trim()).filter(Boolean))];
  return names.length ? names : ['Source not stated'];
};

/** Calendar day keys (YYYY-MM-DD) for the last `days` days ending today, oldest first, in the given zone (default: this device's). */
export function lastDayKeys(days: number, now = Date.now(), timeZone?: string): string[] {
  const format = new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' });
  const [year, month, day] = format.format(new Date(now)).split('-').map(Number);
  return Array.from({ length: days }, (_, index) => new Date(Date.UTC(year, month - 1, day - (days - 1 - index))).toISOString().slice(0, 10));
}

/** Stories per day for one publisher over the last `days` days, oldest first. A story merged from several feeds counts once for each publisher. */
export function publisherDayCounts(items: Dated[], publisher: string, days = 7, now = Date.now(), timeZone?: string): number[] {
  const keys = lastDayKeys(days, now, timeZone);
  const counts = new Map(keys.map(key => [key, 0]));
  const format = new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit' });
  for (const item of items) {
    if (!publisherNames(item.source).includes(publisher)) continue;
    const published = new Date(item.published_at);
    if (!Number.isFinite(published.getTime())) continue;
    const key = format.format(published);
    if (counts.has(key)) counts.set(key, counts.get(key)! + 1);
  }
  return keys.map(key => counts.get(key)!);
}

const LEVELS = '▁▂▃▄▅▆▇█';
/** Text bars scaled to the busiest day; a day with no stories is a dot, so "none" is never confused with "few". */
export function dayCountBars(counts: number[]): string {
  const peak = Math.max(0, ...counts);
  return counts.map(count => count <= 0 ? '·' : LEVELS[Math.min(LEVELS.length - 1, Math.ceil(count / peak * LEVELS.length) - 1)]).join('');
}
