import type { Alert } from './types.ts';

/** The dashboard snapshot carries at most this many alerts; a full snapshot means older ones may exist. */
export const SNAPSHOT_ALERT_LIMIT = 500;
export const OLDER_PAGE_SIZE = 100;

const newer = (a: Alert, b: Alert) => a.created_at !== b.created_at ? a.created_at > b.created_at : a.id > b.id;

/** Cursor of the oldest alert held, in the service's (created_at, id) order; null when nothing is loaded. */
export function oldestCursor(alerts: Alert[]): { before_created_at: string; before_id: string } | null {
  let oldest: Alert | null = null;
  for (const alert of alerts) if (!oldest || newer(oldest, alert)) oldest = alert;
  return oldest ? { before_created_at: oldest.created_at, before_id: oldest.id } : null;
}

export function olderAlertsPath(cursor: { before_created_at: string; before_id: string }, limit = OLDER_PAGE_SIZE): string {
  return `/api/alerts?limit=${limit}&before_created_at=${encodeURIComponent(cursor.before_created_at)}&before_id=${encodeURIComponent(cursor.before_id)}`;
}

/** Snapshot alerts win (they carry current read state); older pages follow, newest first, without repeats. */
export function mergeOlderAlerts(snapshot: Alert[], older: Alert[]): Alert[] {
  const seen = new Set(snapshot.map(alert => alert.id));
  return [...snapshot, ...older.filter(alert => !seen.has(alert.id)).sort((a, b) => newer(a, b) ? -1 : 1)];
}

/** Mirror the service's read/unread/snooze result on a loaded older alert until the next page load. */
export function applyLocalAlertAction(alert: Alert, action: string, now = Date.now(), hours = 1): Alert {
  if (action === 'read') return { ...alert, read_at: new Date(now).toISOString(), snoozed_until: null };
  if (action === 'unread') return { ...alert, read_at: null };
  if (action === 'snooze') return { ...alert, snoozed_until: new Date(now + hours * 3600_000).toISOString() };
  if (action === 'unsnooze') return { ...alert, snoozed_until: null };
  return alert;
}
