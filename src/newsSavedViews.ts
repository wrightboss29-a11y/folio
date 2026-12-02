export type NewsFilterState = {
  windowHours: 24 | 168 | 720;
  symbol: string;
  group: string;
  sourceScope: 'all' | 'company' | 'market';
  query: string;
  topic: string;
  sortMode: 'priority' | 'newest';
  reviewScope: 'all' | 'ready' | 'active' | 'error';
  signal: 'all' | 'events' | 'earnings' | 'deals' | 'risks' | 'macro';
  detailScope: 'all' | 'excerpt' | 'headline';
  articleTextScope: 'all' | 'feed' | 'page' | 'blocked' | 'unavailable' | 'expired' | 'unchecked';
};

export type SavedNewsView = { id: string; name: string; filters: NewsFilterState };

export const NEWS_SAVED_VIEWS_KEY = 'folio-news-saved-views-v1';
export const MAX_SAVED_NEWS_VIEWS = 12;

const isRecord = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value);
const isOneOf = <T extends string | number>(value: unknown, options: readonly T[]): value is T => options.includes(value as T);

function cleanFilters(value: unknown): NewsFilterState | null {
  if (!isRecord(value)) return null;
  if (!isOneOf(value.windowHours, [24, 168, 720] as const)
    || !isOneOf(value.sourceScope, ['all', 'company', 'market'] as const)
    || !isOneOf(value.sortMode, ['priority', 'newest'] as const)
    || !isOneOf(value.reviewScope, ['all', 'ready', 'active', 'error'] as const)
    || !isOneOf(value.signal, ['all', 'events', 'earnings', 'deals', 'risks', 'macro'] as const)
    || !isOneOf(value.detailScope, ['all', 'excerpt', 'headline'] as const)
    || !isOneOf(value.articleTextScope, ['all', 'feed', 'page', 'blocked', 'unavailable', 'expired', 'unchecked'] as const)
    || typeof value.symbol !== 'string' || value.symbol.length > 20 || !/^[a-z0-9.-]*$/i.test(value.symbol)
    || typeof value.group !== 'string' || value.group.length > 100
    || typeof value.query !== 'string' || value.query.length > 240
    || typeof value.topic !== 'string' || value.topic.length > 100) return null;
  return {
    windowHours: value.windowHours,
    symbol: value.symbol,
    group: value.group,
    sourceScope: value.sourceScope,
    query: value.query,
    topic: value.topic,
    sortMode: value.sortMode,
    reviewScope: value.reviewScope,
    signal: value.signal,
    detailScope: value.detailScope,
    articleTextScope: value.articleTextScope,
  };
}

export function readSavedNewsViews(): SavedNewsView[] {
  try {
    const raw = localStorage.getItem(NEWS_SAVED_VIEWS_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(parsed)) return [];
    const seen = new Set<string>();
    return parsed.flatMap((entry): SavedNewsView[] => {
      if (!isRecord(entry) || typeof entry.id !== 'string' || !entry.id || entry.id.length > 100
        || typeof entry.name !== 'string' || !entry.name.trim() || entry.name.trim().length > 40) return [];
      const filters = cleanFilters(entry.filters);
      const name = entry.name.trim();
      const normalizedName = name.toLocaleLowerCase();
      if (!filters || seen.has(normalizedName)) return [];
      seen.add(normalizedName);
      return [{ id: entry.id, name, filters }];
    }).slice(0, MAX_SAVED_NEWS_VIEWS);
  } catch {
    return [];
  }
}

export function sanitizeSavedNewsFilters(filters: NewsFilterState, symbols: Set<string>, groups: Set<string>, topics: Set<string>) {
  const result = { ...filters };
  const changed: string[] = [];
  if (result.symbol !== 'all' && !symbols.has(result.symbol)) { result.symbol = 'all'; changed.push('company'); }
  if (result.group !== 'all' && !groups.has(result.group)) { result.group = 'all'; changed.push('group'); }
  if (result.topic !== 'all' && !topics.has(result.topic)) { result.topic = 'all'; changed.push('topic'); }
  return { filters: result, changed };
}

export function sameNewsFilters(left: NewsFilterState, right: NewsFilterState) {
  return Object.keys(left).every(key => left[key as keyof NewsFilterState] === right[key as keyof NewsFilterState]);
}

export function newNewsViewId() {
  return globalThis.crypto?.randomUUID?.() || `news-view-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}
