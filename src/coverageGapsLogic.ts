export type QuietCompany = { symbol: string; name: string; last_at: string | null; days_since: number | null };
export type QuietCoverage = { days: number; companies: QuietCompany[] };

export const QUIET_WINDOWS = [7, 14, 30, 90];

// Anything that is not the expected shape is treated as "no data", so an old service renders nothing.
export function normalizeQuiet(data: unknown): QuietCoverage | null {
  const d = data as Partial<QuietCoverage> | null;
  if (!d || typeof d.days !== 'number' || !Array.isArray(d.companies)) return null;
  const companies = d.companies.filter(c => c && typeof c.symbol === 'string')
    .map(c => ({ symbol: c.symbol, name: String(c.name ?? ''), last_at: c.last_at ?? null, days_since: c.days_since ?? null }));
  return { days: d.days, companies };
}

export function gapLabel(company: QuietCompany, days: number): string {
  if (company.last_at === null || company.days_since === null) return 'None saved';
  return `No saved news or filings in ${days} days`;
}

export function lastSeenLabel(company: QuietCompany, timezone?: string): string {
  if (company.last_at === null || company.days_since === null) return 'No saved news or filings';
  const parsed = new Date(company.last_at);
  const date = Number.isNaN(parsed.valueOf()) ? '' : parsed.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: timezone });
  return `Newest saved item ${company.days_since} days ago${date ? ` (${date})` : ''}`;
}
