export type Freshness = 'fresh' | 'aging' | 'stale' | 'unknown';

export function parseTime(value: string | number | Date | null | undefined): number | null {
  if (value == null || value === '') return null;
  const ms = value instanceof Date ? value.getTime() : typeof value === 'number' ? value : Date.parse(value);
  return Number.isFinite(ms) ? ms : null;
}

// "4 min ago" style age. Times more than a minute in the future are reported as such, not as "just now".
export function describeAge(value: string | number | Date | null | undefined, now = Date.now()): string | null {
  const ms = parseTime(value);
  if (ms === null) return null;
  const diff = now - ms;
  if (diff < -60_000) return 'in the future';
  const minutes = Math.floor(Math.max(diff, 0) / 60_000);
  if (minutes < 1) return 'just now';
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${hours} h ago`;
  return `${Math.floor(hours / 24)} days ago`;
}

export function absoluteTime(value: string | number | Date | null | undefined, timeZone?: string): string | null {
  const ms = parseTime(value);
  if (ms === null) return null;
  try {
    return new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short', timeZone }).format(ms);
  } catch { return new Date(ms).toISOString(); }
}

export function freshnessOf(value: string | number | Date | null | undefined, now: number, freshMs: number, staleMs: number): Freshness {
  const ms = parseTime(value);
  if (ms === null || ms > now + 60_000) return 'unknown';
  const age = now - ms;
  return age <= freshMs ? 'fresh' : age <= staleMs ? 'aging' : 'stale';
}
