/** Pure helpers for service-wide search, saved searches and Folio-saved notes (see backend/insights.py). */
import { dateKeyInTimeZone } from './calendar.ts';
export const SEARCH_SCOPES = ['all', 'tickers', 'notes', 'events', 'alerts'] as const;
export type SearchScope = typeof SEARCH_SCOPES[number];
export const MIN_QUERY = 2;
export const MAX_TAGS = 10;
export const MAX_TAG_LENGTH = 30;

export type SearchTicker = { symbol: string; name: string; status: string };
export type SearchNote = { symbol: string; note: string; tags: string[]; updated_at: string };
export type SearchEvent = { id: string; symbol: string | null; kind: string; title: string; published_at: string | null; occurs_at: string | null };
export type SearchAlert = { id: string | number; symbol: string | null; kind: string; title: string; created_at: string; read_at: string | null };
export type SearchResult = { query: string; tickers?: SearchTicker[]; notes?: SearchNote[]; events?: SearchEvent[]; alerts?: SearchAlert[] };
export type SavedSearch = { id: string; name: string; query: string; scope: SearchScope; created_at: string };

export type ResultRow = { key: string; title: string; detail: string; symbol: string | null; date?: string | null };
export type ResultGroup = { label: string; rows: ResultRow[] };

/** The /api/search path, or null while the query is too short to send (the service accepts 1 to 100 characters). */
export function searchPath(query: string, scope: SearchScope): string | null {
  const q = query.trim();
  if (q.length < MIN_QUERY || q.length > 100) return null;
  return `/api/search?q=${encodeURIComponent(q)}&scope=${scope}&limit=20`;
}

/** Comma-separated tags as the service stores them: trimmed, case-insensitive unique, order kept. */
export function parseTags(text: string): string[] {
  const seen = new Map<string, string>();
  for (const raw of text.split(',')) {
    const tag = raw.trim();
    if (tag && !seen.has(tag.toLowerCase())) seen.set(tag.toLowerCase(), tag);
  }
  return [...seen.values()];
}

/** A message for tags the service would refuse, or '' when they are fine. */
export function tagProblem(tags: string[]): string {
  if (tags.length > MAX_TAGS) return `Use at most ${MAX_TAGS} tags.`;
  const long = tags.find(tag => tag.length > MAX_TAG_LENGTH);
  return long ? `Tag "${long.slice(0, 12)}…" is longer than ${MAX_TAG_LENGTH} characters.` : '';
}

/** Timestamps (with a time part) are shown as the date in the user's timezone; date-only values pass through. */
const day = (value: string | null | undefined, timezone?: string) => !value ? null : timezone && value.includes('T') && !Number.isNaN(Date.parse(value)) ? dateKeyInTimeZone(new Date(value), timezone) : value.slice(0, 10);

/** Non-empty result groups in display order. Missing event/alert dates stay null (shown as "—"), never guessed. */
export function groupResults(result: SearchResult | null, timezone?: string): ResultGroup[] {
  if (!result) return [];
  const groups: ResultGroup[] = [
    { label: 'Tickers', rows: (result.tickers || []).map(t => ({ key: `t:${t.symbol}`, title: t.symbol, detail: `${t.name}${t.status === 'watching' ? '' : ` · ${t.status}`}`, symbol: t.symbol })) },
    { label: 'Folio notes', rows: (result.notes || []).map(n => ({ key: `n:${n.symbol}`, title: n.symbol, detail: [n.note.slice(0, 140), n.tags.length ? `Tags: ${n.tags.join(', ')}` : ''].filter(Boolean).join(' · '), symbol: n.symbol, date: day(n.updated_at, timezone) })) },
    { label: 'Events', rows: (result.events || []).map(e => ({ key: `e:${e.id}`, title: e.title, detail: [e.symbol, e.kind].filter(Boolean).join(' · '), symbol: e.symbol, date: day(e.occurs_at || e.published_at, timezone) })) },
    { label: 'Alerts', rows: (result.alerts || []).map(a => ({ key: `a:${a.id}`, title: a.title, detail: [a.symbol, a.kind, a.read_at ? 'read' : 'unread'].filter(Boolean).join(' · '), symbol: a.symbol, date: day(a.created_at, timezone) })) },
  ];
  return groups.filter(group => group.rows.length);
}
