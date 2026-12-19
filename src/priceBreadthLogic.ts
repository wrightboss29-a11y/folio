export type BreadthGroup = { label: string; symbols: string[] };
export type BreadthLine = { key: string; summary: string; groups: BreadthGroup[] };
export type BreadthView = { asOf: string | null; counted: number; stale: string[]; behind: string; lines: BreadthLine[] };

const date = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const list = (v: unknown): string[] | null => Array.isArray(v) && v.every(s => typeof s === 'string' && s) ? v as string[] : null;

/** Turns /api/breadth into three summary lines with their symbols. Counts are the list lengths; an unexpected shape means no panel. */
export function breadthView(data: unknown): BreadthView | null {
  const d = data as Record<string, unknown> | null;
  if (!d || typeof d !== 'object') return null;
  const sec = (name: string, keys: string[]) => {
    const s = d[name] as Record<string, unknown> | null;
    const out = s && typeof s === 'object' ? keys.map(k => list(s[k])) : [];
    return out.length && out.every(Boolean) ? out as string[][] : null;
  };
  const day = sec('day', ['up', 'down', 'unchanged', 'no_back_to_back']);
  const avg = sec('average', ['above', 'not_above', 'not_enough_history']);
  const ext = sec('extremes', ['highs', 'lows', 'not_enough_history']);
  const stale = list(d.stale ?? []);
  if (!day || !avg || !ext || !stale) return null;
  const [up, down, same, noPair] = day, [above, notAbove, avgShort] = avg, [highs, lows, extShort] = ext;
  const counted = up.length + down.length + same.length + noPair.length;
  const g = (label: string, symbols: string[]) => ({ label, symbols });
  const lines: BreadthLine[] = [
    { key: 'day', summary: `${up.length} up · ${down.length} down · ${same.length} unchanged of ${up.length + down.length + same.length} with back-to-back closes`,
      groups: [g('Up', up), g('Down', down), g('Unchanged', same), g('No back-to-back close', noPair)] },
    { key: 'average', summary: `Above the average of their last 50 saved closes: ${above.length} of ${above.length + notAbove.length}`,
      groups: [g('Above', above), g('At or below', notAbove), g('Fewer than 50 saved closes', avgShort)] },
    { key: 'extremes', summary: `Highest close of their last 20 saved closes: ${highs.length} · lowest: ${lows.length} of ${counted - extShort.length}`,
      groups: [g('Highs', highs), g('Lows', lows), g('Fewer than 20 saved closes', extShort)] },
  ];
  const b = d.behind && typeof d.behind === 'object' ? Object.entries(d.behind as Record<string, unknown>).filter(([, v]) => date(v)) as [string, string][] : [];
  const behind = b.map(([s, v]) => `${s} (${v.replace(/-/g, '\u2011')})`).join(', ');
  return { asOf: date(d.as_of) ? d.as_of : null, counted, stale, behind, lines };
}
