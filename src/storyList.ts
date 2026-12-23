/** Pure helpers for the News list: read/saved marks, CSV export, per-publisher counts, last-seen time, active-filter labels. */
export type StoryFlag = { read: boolean; saved: boolean };
export type ListStory = { id: string; title: string; url: string; source: string; published_at: string; symbol: string };
export type ReadFilter = 'all' | 'unread' | 'saved';

export const LAST_SEEN_KEY = 'folio-news-last-seen-v1';

/** Accepts the service's flag rows and drops anything malformed. Rows with neither flag set are not kept. */
export function parseFlags(data: unknown): Map<string, StoryFlag> {
  const out = new Map<string, StoryFlag>();
  const rows = (data as { flags?: unknown } | null)?.flags;
  if (!Array.isArray(rows)) return out;
  for (const row of rows) {
    const id = (row as { story_id?: unknown })?.story_id;
    if (typeof id !== 'string' || !id) continue;
    const read = (row as { read?: unknown }).read === true, saved = (row as { saved?: unknown }).saved === true;
    if (read || saved) out.set(id, { read, saved });
  }
  return out;
}

/** Applies a partial change; a flag that ends up with neither mark set is removed, matching what the service returns. */
export function withFlag(flags: Map<string, StoryFlag>, id: string, patch: Partial<StoryFlag>): Map<string, StoryFlag> {
  const next = new Map(flags);
  const merged = { read: false, saved: false, ...flags.get(id), ...patch };
  if (merged.read || merged.saved) next.set(id, merged); else next.delete(id);
  return next;
}

/** Ids split into chunks the service accepts (at most 500 per call). */
export function chunk<T>(items: T[], size = 500): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < items.length; i += size) out.push(items.slice(i, i + size));
  return out;
}

/** A stored last-seen time is used only if it is a plausible past instant. */
export function parseLastSeen(value: unknown, now = Date.now()): number | null {
  const ms = typeof value === 'string' && /^\d{10,14}$/.test(value) ? Number(value) : NaN;
  return Number.isFinite(ms) && ms > 0 && ms <= now + 60_000 ? ms : null;
}

export function countNewerThan<T extends { published_at: string }>(items: T[], since: number | null): number {
  if (since === null) return 0;
  return items.filter(item => Date.parse(item.published_at) > since).length;
}

/** Index of the first story at or before `since` in a newest-first list, or -1 when every or no story is newer. */
export function dividerIndex<T extends { published_at: string }>(items: T[], since: number | null): number {
  if (since === null) return -1;
  const index = items.findIndex(item => !(Date.parse(item.published_at) > since));
  return index > 0 ? index : -1;
}

/** Spreadsheet cells starting with = + - @ tab or CR can run as formulas; a leading apostrophe stops that. */
export function csvCell(value: unknown): string {
  let text = value == null ? '' : String(value).replace(/\r\n|\r|\n/g, ' ');
  if (/^[=+\-@\t]/.test(text)) text = `'${text}`;
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** Exactly the fields shown in the list. Missing values stay empty; nothing is derived or scored. */
export function storiesToCsv(items: ListStory[]): string {
  const header = ['published_at', 'source', 'tickers', 'title', 'url'];
  const rows = items.map(item => [item.published_at, item.source, item.symbol, item.title, item.url].map(csvCell).join(','));
  return [header.join(','), ...rows].join('\r\n') + '\r\n';
}

export type SourceRow = { source: string; count: number; newest: string };
/** Publisher names come from the story's source label; a label merged from several feeds ("A · B") counts once for each. */
export function sourceBreakdown(items: { source: string; published_at: string }[]): SourceRow[] {
  const map = new Map<string, SourceRow>();
  for (const item of items) {
    const names = [...new Set((item.source || '').split(' · ').map(name => name.trim()).filter(Boolean))];
    for (const name of names.length ? names : ['Source not stated']) {
      const row = map.get(name) || { source: name, count: 0, newest: '' };
      row.count++;
      if (Date.parse(item.published_at) > (Date.parse(row.newest) || 0)) row.newest = item.published_at;
      map.set(name, row);
    }
  }
  return [...map.values()].sort((a, b) => b.count - a.count || a.source.localeCompare(b.source));
}

export type FilterKey = 'symbol' | 'group' | 'sourceScope' | 'query' | 'topic' | 'signal' | 'detailScope' | 'articleTextScope' | 'reviewScope' | 'readFilter';
const FILTER_NAMES: Record<FilterKey, string> = { symbol: 'Company', group: 'Group', sourceScope: 'Source scope', query: 'Search', topic: 'Topic', signal: 'Event wording', detailScope: 'Source detail', articleTextScope: 'Article text', reviewScope: 'AI review', readFilter: 'Read state' };
/** Filters that differ from their "all" default, in the order a reader would meet them. Window and order are not filters that hide items by themselves. */
export function activeFilters(state: Partial<Record<FilterKey, string>>): { key: FilterKey; label: string }[] {
  return (Object.keys(FILTER_NAMES) as FilterKey[]).filter(key => {
    const value = (state[key] ?? '').trim();
    return value !== '' && value !== 'all';
  }).map(key => ({ key, label: `${FILTER_NAMES[key]}: ${(state[key] as string).trim()}` }));
}

/** Next story id for j (1) or k (-1). With nothing focused, j starts at the first and k at the last. Stays at the ends. */
export function stepFocus(ids: string[], current: string, direction: 1 | -1): string {
  if (!ids.length) return '';
  const at = ids.indexOf(current);
  if (at < 0) return direction === 1 ? ids[0] : ids[ids.length - 1];
  return ids[Math.min(ids.length - 1, Math.max(0, at + direction))];
}
