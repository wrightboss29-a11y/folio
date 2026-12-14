// A concentration limit the user sets for themselves. Folio only compares saved weights with it; it never suggests an action.
export const CONCENTRATION_KEY = 'folio-concentration-limit-v1';
export const MIN_LIMIT = 5;
export const MAX_LIMIT = 100;

/** A whole or decimal percentage from MIN_LIMIT to MAX_LIMIT, or null when the box is empty or invalid. */
export function parseLimit(value: string | null | undefined): number | null {
  if (value == null || !value.trim()) return null;
  const number = Number(value);
  return Number.isFinite(number) && number >= MIN_LIMIT && number <= MAX_LIMIT ? number : null;
}

export const readLimit = (store: Pick<Storage, 'getItem'> | undefined): number | null => { try { return parseLimit(store?.getItem(CONCENTRATION_KEY)); } catch { return null; } };
export const writeLimit = (store: Pick<Storage, 'setItem' | 'removeItem'> | undefined, limit: number | null) => {
  try { if (limit == null) store?.removeItem(CONCENTRATION_KEY); else store?.setItem(CONCENTRATION_KEY, String(limit)); } catch { /* the limit then lasts for this visit only */ }
};

export type WeightRow = { name: string; weight: number };

/** Positions and groups whose weight is above the limit, largest first. Group weights overlap, so they are listed separately. */
export function concentrationWarnings(limit: number | null, positions: WeightRow[], groups: WeightRow[]): { positions: string[]; groups: string[] } {
  if (limit == null) return { positions: [], groups: [] };
  // An unpriced (null) weight is skipped, not a crash.
  const over = (rows: WeightRow[]) => rows.filter(row => Number.isFinite(row.weight) && Number(row.weight.toFixed(1)) > limit).sort((a, b) => b.weight - a.weight).map(row => `${row.name} is ${row.weight.toFixed(1)}% of priced holdings, above your ${limit}% limit.`);
  return { positions: over(positions), groups: over(groups) };
}
