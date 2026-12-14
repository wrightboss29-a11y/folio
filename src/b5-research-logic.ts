// Pure helpers for the Batch 5 research hub. Counts describe saved items only.

/** SVG polyline points for a count series, scaled to the series' own maximum; flat line at the bottom when all zero. */
export function sparkPoints(counts: number[], width = 120, height = 24): string {
  if (!counts.length) return '';
  const max = Math.max(1, ...counts);
  const step = counts.length > 1 ? width / (counts.length - 1) : 0;
  return counts.map((n, i) => `${(i * step).toFixed(1)},${(height - (n / max) * (height - 2) - 1).toFixed(1)}`).join(' ');
}

/** Saved items in the last 7 days of the series against the 7 days before them. */
export function weekChange(counts: number[]): { thisWeek: number; lastWeek: number } {
  const sum = (part: number[]) => part.reduce((a, b) => a + b, 0);
  return { thisWeek: sum(counts.slice(-7)), lastWeek: sum(counts.slice(-14, -7)) };
}

/** Split text into plain and matched parts (case-insensitive) so matches can be wrapped in <mark> without HTML. */
export function highlightParts(text: string, query: string): { text: string; match: boolean }[] {
  const q = query.trim().toLowerCase();
  if (!q) return [{ text, match: false }];
  const lower = text.toLowerCase(), parts: { text: string; match: boolean }[] = [];
  let at = 0;
  for (let hit = lower.indexOf(q); hit >= 0; hit = lower.indexOf(q, hit + q.length)) {
    if (hit > at) parts.push({ text: text.slice(at, hit), match: false });
    parts.push({ text: text.slice(hit, hit + q.length), match: true });
    at = hit + q.length;
  }
  if (at < text.length) parts.push({ text: text.slice(at), match: false });
  return parts;
}

type Note = { symbol: string; note: string; tags: string[]; updated_at: string };
type DiaryEntry = { symbol: string; body: string; created_at: string };

/** Notes and diary entries as one Markdown document, in saved order. */
export function notesMarkdown(notes: Note[], diary: DiaryEntry[], exported: Date): string {
  const lines = [`# Folio notes and diary`, '', `Exported ${exported.toISOString()}`, '', '## Company notes', ''];
  if (!notes.length) lines.push('No saved notes.', '');
  for (const n of notes) {
    lines.push(`### ${n.symbol}`, '', `Updated ${n.updated_at}${n.tags.length ? ` · Tags: ${n.tags.join(', ')}` : ''}`, '', n.note.trim() || '(no text)', '');
  }
  lines.push('## Diary', '');
  if (!diary.length) lines.push('No diary entries.', '');
  for (const d of diary) lines.push(`### ${d.created_at} · ${d.symbol}`, '', d.body.trim() || '(no text)', '');
  return lines.join('\n');
}

// Display choices only. Notes, reading lists, saved views and pins have their own backup in Settings; server address
// and session are never exported.
export const UI_PREF_KEYS = ['folio-theme', 'folio-sidebar-open-v1', 'folio-reduced-data-v1', 'folio-analysis-tab', 'folio-earnings-view',
  'folio-alert-inbox-filter', 'folio-event-inbox-filter', 'folio-calendar-preferences', 'folio-calendar-visible-categories',
  'folio-chart-prefs-v1', 'folio-compare-symbols', 'folio-holding-filter', 'folio-holding-sort', 'folio-watchlist-filter', 'folio-watchlist-sort',
  'folio-news-pulse-sort', 'folio-readings-filter', 'folio-market-ai-ready-only', 'folio-market-breakdown-v1', 'folio-market-density-v1',
  'folio-market-mover-filters-v1', 'folio-market-muted-publishers-v1', 'folio-market-screen-layout-v1', 'folio-market-screen-preset-v1',
  'folio-market-screen-sizes-v1', 'folio-market-screen-view-v1', 'folio-market-screen-visibility-v1', 'folio-concentration-limit-v1'];
export const UI_PREFS_FORMAT = 'folio-ui-preferences';

export function exportUiPrefs(storage: Pick<Storage, 'getItem'>): { file: string; count: number } {
  const items: Record<string, string> = {};
  for (const key of UI_PREF_KEYS) { try { const v = storage.getItem(key); if (v != null) items[key] = v; } catch { /* unreadable: skip */ } }
  return { file: JSON.stringify({ format: UI_PREFS_FORMAT, version: 1, items }, null, 2), count: Object.keys(items).length };
}

/** Known preference keys with string values from a preferences file; anything else is ignored. */
export function parseUiPrefs(text: string): { items: Record<string, string> } | { error: string } {
  if (text.length > 200_000) return { error: 'This file is too large to be a Folio preferences file.' };
  let parsed: unknown;
  try { parsed = JSON.parse(text); } catch { return { error: 'This file is not valid JSON.' }; }
  const file = parsed as { format?: unknown; items?: unknown } | null;
  if (!file || file.format !== UI_PREFS_FORMAT || !file.items || typeof file.items !== 'object' || Array.isArray(file.items)) return { error: 'This is not a Folio preferences file.' };
  const items: Record<string, string> = {};
  for (const [key, value] of Object.entries(file.items as Record<string, unknown>))
    if (UI_PREF_KEYS.includes(key) && typeof value === 'string' && value.length <= 20_000) items[key] = value;
  return Object.keys(items).length ? { items } : { error: 'The file has no Folio display preferences.' };
}

/** Only http(s) links from saved rows become clickable. */
export function safeHttpUrl(value: string): string | undefined {
  try { const u = new URL(value); return (u.protocol === 'https:' || u.protocol === 'http:') && !u.username && !u.password ? u.href : undefined; }
  catch { return undefined; }
}
