import type { EventItem } from './types';

const MATCH_WINDOW_MS = 72 * 60 * 60 * 1000;

export type PrimarySourceCheck = {
  match: EventItem | null;
};

function executiveRole(text: string): string | null {
  const normalized = text.toLocaleLowerCase();
  if (/\b(?:ceo|chief executive officer)\b/.test(normalized)) return 'CEO';
  if (/\b(?:cfo|chief financial officer)\b/.test(normalized)) return 'CFO';
  if (/\b(?:chair|chairman|chairwoman|chairperson)\b/.test(normalized)) return 'board chair';
  if (/\bfounder\b/.test(normalized)) return 'founder';
  if (/\bpresident\b/.test(normalized)) return 'president';
  return null;
}

function executiveChangeRole(item: EventItem): string | null {
  const text = `${item.title} ${item.summary || ''}`;
  if (!/\b(?:resign\w*|step(?:s|ping)?\s+down|depart\w*|leav\w*|retir\w*|appoint\w*|nam\w*\s+as|interim|successor|transition|replac\w*)\b/i.test(text)) return null;
  return executiveRole(text);
}

function isPrimarySource(item: EventItem): boolean {
  return item.kind === 'filing' || item.kind === 'company';
}

/**
 * Relates publisher headlines about executive changes to issuer/SEC records
 * already loaded for the same ticker and role. A missing match means only
 * that no matching primary item is in this current evidence set.
 */
export function buildExecutivePrimarySourceChecks(items: EventItem[]): Map<string, PrimarySourceCheck> {
  const primaries = items.flatMap(item => {
    if (!isPrimarySource(item)) return [];
    const role = executiveChangeRole(item);
    const published = Date.parse(item.published_at);
    return role && Number.isFinite(published) ? [{ item, role, published }] : [];
  });
  const checks = new Map<string, PrimarySourceCheck>();

  for (const item of items) {
    if (item.kind !== 'news' || !/^publisher news\b/i.test(item.source.trim())) continue;
    const role = executiveChangeRole(item);
    const published = Date.parse(item.published_at);
    if (!role || !Number.isFinite(published)) continue;
    const match = primaries
      .filter(primary => primary.item.symbol.toUpperCase() === item.symbol.toUpperCase()
        && primary.role === role
        && Math.abs(primary.published - published) <= MATCH_WINDOW_MS)
      .sort((a, b) => Math.abs(a.published - published) - Math.abs(b.published - published)
        || Number(b.item.kind === 'filing') - Number(a.item.kind === 'filing'))[0]?.item ?? null;
    checks.set(item.id, { match });
  }
  return checks;
}
