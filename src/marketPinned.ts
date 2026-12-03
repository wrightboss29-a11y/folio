// Tickers the user pinned to the top of the Market screen. Only symbols from the tracked list are ever shown; a pin never creates data.
export const PINNED_KEY = 'folio-market-pinned-v1';
export const MAX_PINNED = 12;

type ReadStorage = Pick<Storage, 'getItem'>;
const browserStorage = (): ReadStorage | null => { try { return typeof localStorage === 'undefined' ? null : localStorage; } catch { return null; } };

const SYMBOL = /^[A-Z0-9][A-Z0-9.\-^=]{0,11}$/;

/** Keeps valid, unique, upper-case symbols in saved order, at most MAX_PINNED. */
export function cleanPinned(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  const out: string[] = [];
  for (const item of value) {
    const symbol = typeof item === 'string' ? item.trim().toUpperCase() : '';
    if (SYMBOL.test(symbol) && !out.includes(symbol)) out.push(symbol);
    if (out.length >= MAX_PINNED) break;
  }
  return out;
}

export function readPinned(storage: ReadStorage | null = browserStorage()): string[] {
  try { return cleanPinned(JSON.parse(storage?.getItem(PINNED_KEY) || '[]')); } catch { return []; }
}

/** Adds a symbol (up to the limit) or removes it when it is already pinned. */
export function togglePinned(list: string[], symbol: string): string[] {
  const upper = symbol.trim().toUpperCase();
  if (list.includes(upper)) return list.filter(item => item !== upper);
  return cleanPinned([...list, upper]);
}

/** Pinned items that are still tracked, in pin order, and the pinned symbols that no longer are. */
export function resolvePinned<T extends { symbol: string }>(pinned: string[], tracked: T[]): { shown: T[]; missing: string[] } {
  const bySymbol = new Map(tracked.map(item => [item.symbol.toUpperCase(), item]));
  const shown: T[] = [], missing: string[] = [];
  for (const symbol of pinned) {
    const item = bySymbol.get(symbol);
    if (item) shown.push(item); else missing.push(symbol);
  }
  return { shown, missing };
}
