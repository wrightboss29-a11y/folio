export type RemovedHolding = { symbol: string; quantity: number; avg_cost: number; removed_at: string };
export type HistoryEvent = { id: string; symbol: string; kind: string; title: string; url: string; published_at: string; source: string; summary?: string };
export type HistoryCursor = { before_published_at: string; before_id: string };
export type EventPage = { events: HistoryEvent[]; has_more: boolean; next: HistoryCursor | null };

export const HISTORY_PAGE = 25;

/** Same ticker rule as backend store.events_page; '' means no filter, null means invalid. */
export function cleanTicker(value: string): string | null {
  const t = value.trim().toUpperCase();
  if (!t) return '';
  return /^[A-Z0-9][A-Z0-9.\-]{0,31}$/.test(t) ? t : null;
}

export function eventHistoryPath(symbol: string, cursor: HistoryCursor | null, limit = HISTORY_PAGE): string {
  const q = new URLSearchParams({ limit: String(limit) });
  if (symbol) q.set('symbol', symbol);
  if (cursor) { q.set('before_published_at', cursor.before_published_at); q.set('before_id', cursor.before_id); }
  return '/api/events/history?' + q.toString();
}

/** Accept only a well-formed page; anything else is treated as unavailable. */
export function readEventPage(data: unknown): EventPage | null {
  const d = data as Partial<EventPage> | null;
  if (!d || !Array.isArray(d.events)) return null;
  const events = d.events.filter(e => e && typeof e.id === 'string' && typeof e.title === 'string');
  const next = d.next && typeof d.next.before_published_at === 'string' && typeof d.next.before_id === 'string' ? d.next : null;
  return { events, has_more: !!d.has_more && !!next, next };
}

/** Append an older page, dropping rows already shown (a new sync can shift the boundary). */
export function appendPage(shown: HistoryEvent[], page: HistoryEvent[]): HistoryEvent[] {
  const seen = new Set(shown.map(e => e.id));
  return [...shown, ...page.filter(e => !seen.has(e.id))];
}

export function readRemoved(data: unknown): RemovedHolding[] | null {
  const rows = (data as { removed?: unknown } | null)?.removed;
  return Array.isArray(rows) ? rows.filter((r): r is RemovedHolding => !!r && typeof r.symbol === 'string') : null;
}

const num = (v: unknown, digits: number) => typeof v === 'number' && Number.isFinite(v) ? v.toLocaleString('en-US', { maximumFractionDigits: digits }) : '—';
export const fmtQuantity = (v: unknown) => num(v, 6);
export const fmtCost = (v: unknown) => typeof v === 'number' && Number.isFinite(v) ? '$' + v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 4 }) : '—';
// A full timestamp is shown as the local calendar day (02:00Z on Dec 3 is Dec 2 in New York); a bare date stays as given.
export const fmtDay = (v: unknown, timeZone?: string) => {
  if (typeof v !== 'string' || !/^\d{4}-\d{2}-\d{2}/.test(v)) return '—';
  const t = Date.parse(v);
  return v.length <= 10 || Number.isNaN(t) ? v.slice(0, 10) : new Date(t).toLocaleDateString('en-CA', { timeZone });
};
