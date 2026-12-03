// Pure helpers for the Groups today card. Missing data becomes "—", never a zero.

type Mover = { symbol?: string; change_pct?: number | null } | null;
export type GroupPerfData = { as_of?: string | null; groups?: { name?: string; count?: number; priced?: number; avg_change_pct?: number | null; best?: Mover; worst?: Mover }[] };

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const signedPercent = (v: unknown) => num(v) ? `${v > 0 ? '+' : ''}${v.toFixed(2)}%` : '—';
const tone = (v: unknown) => num(v) ? (v > 0 ? 'up' : v < 0 ? 'down' : 'flat') : 'none';
const mover = (m: Mover) => m && typeof m.symbol === 'string' && m.symbol ? { symbol: m.symbol, text: signedPercent(m.change_pct), tone: tone(m.change_pct) } : null;

export function groupsView(data: GroupPerfData | null | undefined) {
  if (!data || !Array.isArray(data.groups)) return null;
  return data.groups
    .filter(g => g && typeof g.name === 'string' && g.name)
    .map(g => ({
      name: g.name as string,
      avg: num(g.avg_change_pct) ? g.avg_change_pct : null,
      text: signedPercent(g.avg_change_pct),
      tone: tone(g.avg_change_pct),
      priced: `${num(g.priced) ? g.priced : 0} of ${num(g.count) ? g.count : 0} priced`,
      best: mover(g.best ?? null),
      worst: mover(g.worst ?? null),
    }))
    // Highest average first; groups with no average go last, by name.
    .sort((a, b) => a.avg === null ? (b.avg === null ? a.name.localeCompare(b.name) : 1) : b.avg === null ? -1 : b.avg - a.avg);
}

/** Markdown for the private notes kept in this browser, newest first. */
export function privateNotesMarkdown(notes: Record<string, { text: string; updated: string }>): string {
  const rows = Object.entries(notes).sort((a, b) => b[1].updated.localeCompare(a[1].updated));
  if (!rows.length) return '# Private notes on this device\n\nNo private notes on this device.\n';
  return '# Private notes on this device\n\n' + rows.map(([symbol, n]) => `## ${symbol}\n\n_Updated ${n.updated}_\n\n${n.text.trim()}\n`).join('\n');
}
