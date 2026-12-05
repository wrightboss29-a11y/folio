import type { Alert } from './types';

export const ALERTS_CAP = 500;
export const TOP_COMPANIES = 8;

export type CompanyAlertRow = { symbol: string; total: number; unread: number; last: string | null };
export type CompanyAlertTally = { rows: CompanyAlertRow[]; shown: number; noSymbol: number; oldest: string | null };

/** Calendar date of an ISO timestamp in the given IANA zone; null when the timestamp is unreadable. */
export function dayInZone(iso: string, timezone: string): string | null {
  const t = new Date(iso);
  if (Number.isNaN(t.getTime())) return null;
  const opts: Intl.DateTimeFormatOptions = { year: 'numeric', month: 'short', day: 'numeric' };
  try { return t.toLocaleDateString('en-US', { ...opts, timeZone: timezone }); }
  catch { return t.toLocaleDateString('en-US', { ...opts, timeZone: 'UTC' }); } // shortcut: bad zone name falls back to UTC
}

/** Top companies by saved-alert count. Only counts what it is given; it never reads today's date. */
export function tallyByCompany(alerts: Alert[], timezone: string, limit = TOP_COMPANIES): CompanyAlertTally {
  const by = new Map<string, CompanyAlertRow & { lastMs: number }>();
  let noSymbol = 0, oldestMs = Infinity;
  for (const a of alerts) {
    const ms = Date.parse(a.created_at);
    if (!Number.isNaN(ms) && ms < oldestMs) oldestMs = ms;
    const symbol = (a.symbol || '').trim().toUpperCase();
    if (!symbol || symbol === 'MACRO') { noSymbol++; continue; } // MACRO marks a macro-event reminder, not a company
    const r = by.get(symbol) ?? { symbol, total: 0, unread: 0, last: null, lastMs: -Infinity };
    r.total++;
    if (!a.read_at) r.unread++;
    if (!Number.isNaN(ms) && ms > r.lastMs) r.lastMs = ms;
    by.set(symbol, r);
  }
  const day = (ms: number) => Number.isFinite(ms) ? dayInZone(new Date(ms).toISOString(), timezone) : null;
  const rows = [...by.values()]
    .sort((x, y) => y.total - x.total || y.unread - x.unread || x.symbol.localeCompare(y.symbol))
    .slice(0, limit)
    .map(({ lastMs, ...r }) => ({ ...r, last: day(lastMs) }));
  return { rows, shown: alerts.length, noSymbol, oldest: day(oldestMs) };
}
