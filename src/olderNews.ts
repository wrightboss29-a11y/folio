/** Paging helpers for stories older than the loaded feed. The archive keeps a stable snapshot; the cursor is a time, not an offset. */
export type OlderQuery = { cursor: string; snapshot?: number; q?: string; source?: string; symbols?: string[]; restrict?: boolean; limit?: number };

/** Oldest valid publish time minus one second as an ISO string, or null when no date is usable. */
export function olderCursor(published: (string | null | undefined)[]): string | null {
  let oldest = Infinity;
  for (const value of published) {
    const time = value ? Date.parse(value) : NaN;
    if (Number.isFinite(time) && time < oldest) oldest = time;
  }
  return Number.isFinite(oldest) ? new Date(oldest - 1000).toISOString() : null;
}

/** Archive request: one row per link (unique=1), at most 100 symbols; restrict=1 limits it to those symbols (none listed = no results). */
export function olderUrl({ cursor, snapshot, q = '', source = '', symbols = [], restrict = false, limit = 50 }: OlderQuery): string {
  const params = new URLSearchParams({ as_of: cursor, kind: 'stories', unique: '1', limit: String(limit), offset: '0', q: q.trim().slice(0, 160), source });
  if (snapshot !== undefined) params.set('snapshot', String(snapshot));
  const wanted = [...new Set(symbols.map(item => item.toUpperCase()).filter(item => /^[A-Z0-9.-]{1,15}$/.test(item)))].slice(0, 100);
  if (restrict || symbols.length) params.set('restrict', '1');
  for (const symbol of wanted) params.append('symbol', symbol);
  return `/api/research/news?${params}`;
}

/** Appends a page without repeating ids already shown. */
export function mergeOlder<T extends { id: string }>(shown: T[], page: T[]): T[] {
  const seen = new Set(shown.map(item => item.id));
  return [...shown, ...page.filter(item => !seen.has(item.id))];
}
