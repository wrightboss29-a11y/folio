export type ServiceDetailsData = {
  sqlite_version?: string | null;
  database_bytes?: number | null;
  wal_bytes?: number | null;
  migrations?: unknown[] | null;
  counts?: Record<string, number | null> | null;
  sources_by_status?: Record<string, number> | null;
  last_source_success?: string | null;
  last_source_attempt?: string | null;
  newest_live_quote?: string | null;
  newest_daily_bar?: string | null;
  server_time?: string | null;
  network?: boolean | null;
};

export const NOT_RECORDED = 'not recorded';

export function formatBytes(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < 0) return NOT_RECORDED;
  if (value < 1024) return `${value} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let size = value / 1024, unit = 0;
  while (size >= 1024 && unit < units.length - 1) { size /= 1024; unit += 1; }
  return `${size.toFixed(size < 10 ? 1 : 0)} ${units[unit]}`;
}

function stamp(value: string | null | undefined, timeZone: string): string {
  if (!value) return NOT_RECORDED;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  // A bare date (a daily bar) has no time of day to convert.
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  return date.toLocaleString('en-US', { timeZone, month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' });
}

/** Label/value pairs for the Service details panel; anything the service did not record reads "not recorded". */
export function serviceDetailRows(details: ServiceDetailsData, timeZone = 'America/New_York'): [string, string][] {
  const counts = details.counts ?? {};
  const count = (key: string) => typeof counts[key] === 'number' ? counts[key]!.toLocaleString('en-US') : NOT_RECORDED;
  const statuses = Object.entries(details.sources_by_status ?? {}).map(([status, n]) => `${n} ${status}`).join(', ');
  return [
    ['Database size', formatBytes(details.database_bytes)],
    ['Write-ahead log size', formatBytes(details.wal_bytes)],
    ['SQLite version', details.sqlite_version || NOT_RECORDED],
    ['Schema migrations applied', Array.isArray(details.migrations) ? String(details.migrations.length) : NOT_RECORDED],
    ['Companies saved', count('instruments')],
    ['Holdings saved', count('positions')],
    ['Events saved', count('events')],
    ['Alerts saved', count('alerts')],
    ['Daily price bars', count('bars')],
    ['Intraday price bars', count('intraday_bars')],
    ['Sources by status', statuses || NOT_RECORDED],
    ['Last successful source check', stamp(details.last_source_success, timeZone)],
    ['Last source attempt', stamp(details.last_source_attempt, timeZone)],
    ['Newest saved live quote', stamp(details.newest_live_quote, timeZone)],
    ['Newest daily bar', stamp(details.newest_daily_bar, timeZone)],
    ['Background collection', details.network == null ? NOT_RECORDED : details.network ? 'Running' : 'Off (no-network mode)'],
  ];
}
