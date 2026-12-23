// "Since your last visit": counts of saved items that arrived after the previous session. Counts only, no interpretation.
export const LAST_VISIT_KEY = 'folio-last-visit-v1';
/** Shorter gaps are not worth a summary (a page reload, a quick return). */
export const MIN_GAP_MS = 30 * 60 * 1000;

export type VisitSummary = { sinceMs: number; newAlerts: number; unreadAlerts: number; newStories: number };

export function readLastVisit(store: Pick<Storage, 'getItem'> | undefined): number | null {
  try {
    const value = Number(store?.getItem(LAST_VISIT_KEY));
    return Number.isFinite(value) && value > 0 ? value : null;
  } catch { return null; }
}

export function writeLastVisit(store: Pick<Storage, 'setItem'> | undefined, now = Date.now()) {
  try { store?.setItem(LAST_VISIT_KEY, String(now)); } catch { /* the summary is then simply skipped next time */ }
}

type AlertLike = { created_at: string; read_at: string | null };
type EventLike = { published_at: string; occurs_at: string | null };

/** Null when there is no earlier visit, the gap is short, or nothing new arrived. Stories are saved company items without a calendar date. */
export function summarizeSinceVisit(lastVisit: number | null, now: number, alerts: AlertLike[], events: EventLike[]): VisitSummary | null {
  if (lastVisit == null || now - lastVisit < MIN_GAP_MS) return null;
  const after = (stamp: string) => { const time = Date.parse(stamp); return Number.isFinite(time) && time > lastVisit && time <= now; };
  const fresh = alerts.filter(alert => after(alert.created_at));
  const newStories = events.filter(event => !event.occurs_at && after(event.published_at)).length;
  if (!fresh.length && !newStories) return null;
  return { sinceMs: now - lastVisit, newAlerts: fresh.length, unreadAlerts: fresh.filter(alert => !alert.read_at).length, newStories };
}

export function gapLabel(ms: number): string {
  const hours = Math.round(ms / 3_600_000);
  if (hours < 1) return 'less than an hour ago';
  if (hours < 48) return `about ${hours} hour${hours === 1 ? '' : 's'} ago`;
  return `about ${Math.round(hours / 24)} days ago`;
}
