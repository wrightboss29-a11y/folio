// Publishers the user chose to hide from the Market screen news list. Kept on this device only; nothing is deleted from the saved stories.
export const MUTED_KEY = 'folio-market-muted-publishers-v1';
export const MAX_MUTED = 50;

type ReadStorage = Pick<Storage, 'getItem'>;
const browserStorage = (): ReadStorage | null => { try { return typeof localStorage === 'undefined' ? null : localStorage; } catch { return null; } };

const same = (a: string, b: string) => a.trim().toLocaleLowerCase() === b.trim().toLocaleLowerCase();

/** Keeps non-empty names of reasonable length, unique ignoring case, at most MAX_MUTED. */
export function cleanMuted(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const out: string[] = [];
  for (const item of value) {
    const name = typeof item === 'string' ? item.trim() : '';
    if (name && name.length <= 80 && !out.some(other => same(other, name))) out.push(name);
    if (out.length >= MAX_MUTED) break;
  }
  return out;
}

export function readMuted(storage: ReadStorage | null = browserStorage()): string[] {
  try { return cleanMuted(JSON.parse(storage?.getItem(MUTED_KEY) || '[]')); } catch { return []; }
}

/** Mutes a publisher, or un-mutes it when it is already muted. */
export function toggleMuted(list: string[], name: string): string[] {
  return list.some(item => same(item, name)) ? list.filter(item => !same(item, name)) : cleanMuted([...list, name]);
}

/** Stories from muted publishers are set aside and counted, never lost. A story with no publisher name is always kept. */
export function applyMute<T extends { source?: string | null }>(items: T[], muted: string[]): { kept: T[]; hidden: number } {
  if (!muted.length) return { kept: items, hidden: 0 };
  const kept = items.filter(item => !item.source || !muted.some(name => same(name, item.source!)));
  return { kept, hidden: items.length - kept.length };
}
