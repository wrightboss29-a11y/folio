import { hasSubstantiveNewsExcerpt } from './newsQuality.ts';
import { canonicalNewsUrl } from './newsComparison.js';

/** Preserve all tracked associations when multiple feed records share one URL. */
export function mergeStorySymbols(...values: string[]): string {
  return [...new Set(values.flatMap(value => (value || '').split(',').map(symbol => symbol.trim()).filter(Boolean)))].sort().join(', ');
}

export function groupSavedArticles<T extends {url:string; symbol:string}>(items: T[]) {
  const groups = new Map<string, T & {linkedSymbols: string}>();
  for (const item of items) {
    const key = canonicalNewsUrl(item.url) || '';
    if (key && groups.has(key)) {
      const group = groups.get(key)!;
      group.linkedSymbols = mergeStorySymbols(group.linkedSymbols, item.symbol);
    } else {
      groups.set(key || `unlinked:${groups.size}`, {...item, linkedSymbols: mergeStorySymbols(item.symbol)});
    }
  }
  return [...groups.values()];
}

/** Recent coverage must be dated in the past, not merely after the cutoff. */
export function isRecentStory(value: string, now: number, days: number): boolean {
  const time = Date.parse(value);
  return Number.isFinite(time) && time <= now && time >= now - days * 24 * 60 * 60 * 1000;
}

export function trackedStorySymbols(value: string, verified: Set<string>): string[] {
  return (value || '').split(',').map(symbol => symbol.trim()).filter(symbol => verified.has(symbol));
}

export function marketReviewEligibility(item: {autoId?: string; title: string; text: string; published_at: string; activity_at?: string | null}, now: number): 'eligible' | 'no-source' | 'thin' | 'old' {
  if (!item.autoId) return 'no-source';
  const excerpt = item.text.includes('\n') ? item.text.split('\n').slice(1).join('\n') : '';
  if (!hasSubstantiveNewsExcerpt(item.title, excerpt)) return 'thin';
  return isRecentStory(item.activity_at || item.published_at, now, item.autoId.startsWith('treasury:yield-curve:') ? 7 : 2) ? 'eligible' : 'old';
}

export function matchesMarketSearch(story: {title:string;text:string;source:string;symbol:string}, query: string): boolean {
  const term=query.trim().toLocaleLowerCase();
  return !term || [story.title,story.text,story.source,story.symbol].join(' ').toLocaleLowerCase().includes(term);
}

/** Merge only items with the server's exact source-and-excerpt fingerprint. */
export function marketStoryIdentity(story:{id:string;story_key?:string|null}):string {
  return story.story_key ? `story:${story.story_key}` : `item:${story.id}`;
}
