import type { EventItem } from './types';

const WINDOW_MS = 72 * 60 * 60 * 1000;

export type PossibleHeadlineCluster = {
  id: string;
  symbol: string;
  title: string;
  items: EventItem[];
  publishers: string[];
  firstPublishedAt: string;
  lastPublishedAt: string;
};

type Candidate = {
  item: EventItem;
  publisher: string;
  title: string;
  normalized: string;
  published: number;
};

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function publisherLabel(item: EventItem): string | null {
  if (!/^publisher news\b/i.test(item.source.trim())) return null;
  return item.source.split('·').map(part => part.trim()).filter(Boolean).at(-1) || null;
}

function normalizedTitle(item: EventItem, publisher: string): { title: string; normalized: string } {
  let title = item.title.trim();
  const outletSuffix = new RegExp(`\\s+(?:-|–|—|\\|)\\s*${escapeRegExp(publisher)}\\s*$`, 'i');
  title = title.replace(outletSuffix, '').trim();
  const normalized = title.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()
    .replace(/&/g, ' and ').replace(/[^\p{L}\p{N}]+/gu, ' ').replace(/\s+/g, ' ').trim();
  return { title, normalized };
}

/**
 * Find conservative, exact normalized headline repeats in already-loaded
 * publisher stories. A match is a wording clue only, never corroboration.
 */
export function groupPossibleSyndication(items: EventItem[]): PossibleHeadlineCluster[] {
  const buckets = new Map<string, Candidate[]>();
  for (const item of items) {
    if (item.kind !== 'news' && item.kind !== 'company') continue;
    const publisher = publisherLabel(item);
    if (!publisher) continue;
    const published = Date.parse(item.published_at);
    if (!Number.isFinite(published)) continue;
    const { title, normalized } = normalizedTitle(item, publisher);
    if (normalized.length < 40 || normalized.split(' ').length < 6) continue;
    const key = `${item.symbol.toUpperCase()}\u0000${normalized}`;
    const rows = buckets.get(key) ?? [];
    rows.push({ item, publisher, title, normalized, published });
    buckets.set(key, rows);
  }

  const clusters: PossibleHeadlineCluster[] = [];
  for (const rows of buckets.values()) {
    rows.sort((a, b) => a.published - b.published || a.item.id.localeCompare(b.item.id));
    let current: Candidate[] = [];
    const save = () => {
      if (current.length < 2) return;
      const publishers = [...new Set(current.map(row => row.publisher))].sort((a, b) => a.localeCompare(b));
      if (publishers.length < 2) return;
      clusters.push({
        id: current[0].item.id,
        symbol: current[0].item.symbol,
        title: current[0].title,
        items: current.map(row => row.item).sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at)),
        publishers,
        firstPublishedAt: current[0].item.published_at,
        lastPublishedAt: current[current.length - 1].item.published_at,
      });
    };
    for (const row of rows) {
      if (current.length && row.published - current[0].published > WINDOW_MS) {
        save();
        current = [];
      }
      current.push(row);
    }
    save();
  }
  return clusters.sort((a, b) => b.items.length - a.items.length || b.lastPublishedAt.localeCompare(a.lastPublishedAt));
}
