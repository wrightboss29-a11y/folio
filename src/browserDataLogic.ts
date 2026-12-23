// Backup and restore of the things Folio keeps only in this browser. Values are stored as the raw strings the app wrote,
// so each screen keeps validating its own data when it reads it back; here only the key and "is JSON" are checked.
export const BROWSER_DATA_KEYS: Record<string, string> = {
  'folio-ticker-notes-v1': 'Private company notes',
  'folio-news-reading-list-v1': 'Saved-stories reading list',
  'folio-news-saved-views-v1': 'Saved news views',
  'folio-pinned-symbols-v1': 'Pinned companies',
};
export const BROWSER_DATA_FORMAT = 'folio-browser-data';
const MAX_BYTES = 2_000_000;

type Reader = Pick<Storage, 'getItem'>;

export function exportBrowserData(storage: Reader | undefined, now = new Date()): { file: string; count: number } {
  const items: Record<string, string> = {};
  for (const key of Object.keys(BROWSER_DATA_KEYS)) {
    try { const value = storage?.getItem(key); if (value) items[key] = value; } catch { /* unreadable: leave it out */ }
  }
  return { file: JSON.stringify({ format: BROWSER_DATA_FORMAT, version: 1, exported: now.toISOString(), items }, null, 2), count: Object.keys(items).length };
}

/** Which saved items a file would restore, or why it cannot be used. Nothing is written here. */
export function parseBrowserData(text: string): { items: Record<string, string> } | { error: string } {
  if (text.length > MAX_BYTES) return { error: 'This file is too large to be a Folio browser backup.' };
  let parsed: unknown;
  try { parsed = JSON.parse(text); } catch { return { error: 'This file is not valid JSON.' }; }
  const file = parsed as { format?: unknown; items?: unknown } | null;
  if (!file || file.format !== BROWSER_DATA_FORMAT || !file.items || typeof file.items !== 'object' || Array.isArray(file.items)) return { error: 'This is not a Folio browser backup.' };
  const items: Record<string, string> = {};
  for (const [key, value] of Object.entries(file.items as Record<string, unknown>)) {
    if (!(key in BROWSER_DATA_KEYS) || typeof value !== 'string') continue; // unknown keys are ignored, never written
    try { JSON.parse(value); } catch { continue; }
    items[key] = value;
  }
  return Object.keys(items).length ? { items } : { error: 'The file has none of the items Folio can restore.' };
}
