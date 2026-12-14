// View logic for the B5 market tables. Values come from /api/b5/market as saved; a missing value is shown as "—", never filled in.
import { cell } from './marketScreenExport.ts';

export type B5Row = {
  symbol: string; name: string; date: string; close: number;
  rs21: number | null; rs63: number | null; vs_sma20: number | null; vs_sma50: number | null; vs_sma200: number | null;
  range_pos: number | null; from_high: number | null; from_low: number | null; atr_pct: number | null;
  corr60: number | null; beta60: number | null; corr_obs: number; up_days: number | null;
  close_location: number | null; day_type: 'inside' | 'outside' | 'neither' | null; monthly: Record<string, number | null>;
};
export type B5Sector = { symbol: string; sector: string; date: string | null; r5: number | null; r21: number | null; r63: number | null };
export type B5Gap = { symbol: string; date: string; gap_pct: number; prev_close: number; open: number; filled_on: string | null };
export type B5Cross = { symbol: string; date: string; direction: 'above' | 'below' };
export type B5Market = { as_of: string | null; benchmark: string; benchmark_date: string | null; months: string[]; rows: B5Row[]; sectors: B5Sector[]; gaps: B5Gap[]; crosses: B5Cross[] };
export type B5Vwap = { feed: string; tracked: number; rows: { symbol: string; name: string; session: string; as_of: string; last: number; vwap: number; vs_vwap_pct: number | null; bars: number }[] };

export type SortKey = 'symbol' | 'rs21' | 'rs63' | 'vs_sma20' | 'vs_sma50' | 'vs_sma200' | 'range_pos' | 'atr_pct' | 'corr60' | 'beta60' | 'up_days' | 'close_location';
export const COLUMNS: { key: SortKey; label: string; title: string }[] = [
  { key: 'rs21', label: '21s vs SPY', title: 'Return over the last 21 saved sessions minus SPY over the same dates, in percentage points' },
  { key: 'rs63', label: '63s vs SPY', title: 'Return over the last 63 saved sessions minus SPY over the same dates, in percentage points' },
  { key: 'vs_sma20', label: 'vs 20d avg', title: 'Latest close against its 20-session average' },
  { key: 'vs_sma50', label: 'vs 50d avg', title: 'Latest close against its 50-session average' },
  { key: 'vs_sma200', label: 'vs 200d avg', title: 'Latest close against its 200-session average' },
  { key: 'range_pos', label: '52w range', title: 'Where the latest close sits in the 252-session high-low range: 0% at the low, 100% at the high' },
  { key: 'atr_pct', label: 'ATR 14', title: 'Average true range over 14 sessions, as % of the latest close' },
  { key: 'corr60', label: 'Corr', title: 'Correlation of daily returns with SPY over the last 60 saved sessions' },
  { key: 'beta60', label: 'Beta', title: 'Beta of daily returns to SPY over the last 60 saved sessions' },
  { key: 'up_days', label: 'Up days', title: 'Sessions out of the last 20 that closed above the previous close' },
  { key: 'close_location', label: 'Close in range', title: "Where the latest close sat in that session's high-low range: 0% at the low, 100% at the high" },
];

const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
export const fmtPct = (v: unknown, digits = 1, signed = true) => finite(v) ? `${signed && v > 0 ? '+' : ''}${v.toFixed(digits)}%` : '—';
export const fmtNum = (v: unknown, digits = 2) => finite(v) ? v.toFixed(digits) : '—';

export function cellText(row: B5Row, key: SortKey): string {
  if (key === 'rs21' || key === 'rs63') return finite(row[key]) ? `${row[key]! > 0 ? '+' : ''}${row[key]!.toFixed(1)} pp` : '—';
  if (key === 'range_pos' || key === 'close_location') return fmtPct(row[key], 0, false);
  if (key === 'atr_pct') return fmtPct(row[key], 1, false);
  if (key === 'corr60' || key === 'beta60') return fmtNum(row[key]);
  if (key === 'up_days') return finite(row.up_days) ? `${row.up_days} of 20` : '—';
  if (key === 'symbol') return row.symbol;
  return fmtPct(row[key]);
}

/** Missing values always sort last, in either direction; ties break by symbol. */
export function sortRows(rows: B5Row[], key: SortKey, dir: 'asc' | 'desc'): B5Row[] {
  return rows.slice().sort((a, b) => {
    if (key === 'symbol') return dir === 'asc' ? a.symbol.localeCompare(b.symbol) : b.symbol.localeCompare(a.symbol);
    const x = a[key], y = b[key];
    if (!finite(x) || !finite(y)) return finite(x) === finite(y) ? a.symbol.localeCompare(b.symbol) : finite(x) ? -1 : 1;
    return (dir === 'asc' ? x - y : y - x) || a.symbol.localeCompare(b.symbol);
  });
}

export function filterRows(rows: B5Row[], query: string): B5Row[] {
  const term = query.trim().toLocaleLowerCase();
  return term ? rows.filter(row => `${row.symbol} ${row.name}`.toLocaleLowerCase().includes(term)) : rows;
}

export type B5Prefs = { sort: SortKey; dir: 'asc' | 'desc'; query: string };
export const B5_PREFS_KEY = 'folio-b5-market-v1';
export const DEFAULT_B5_PREFS: B5Prefs = { sort: 'rs63', dir: 'desc', query: '' };
const KEYS: SortKey[] = ['symbol', ...COLUMNS.map(c => c.key)];

/** Each field is checked on its own; storage is optional. */
export function readB5Prefs(storage: Pick<Storage, 'getItem'> | null = globalThis.localStorage ?? null): B5Prefs {
  try {
    const raw = JSON.parse(storage?.getItem(B5_PREFS_KEY) || 'null') as Record<string, unknown> | null;
    if (!raw || typeof raw !== 'object') return { ...DEFAULT_B5_PREFS };
    return { sort: KEYS.includes(raw.sort as SortKey) ? raw.sort as SortKey : DEFAULT_B5_PREFS.sort,
      dir: raw.dir === 'asc' ? 'asc' : 'desc', query: typeof raw.query === 'string' ? raw.query.slice(0, 100) : '' };
  } catch { return { ...DEFAULT_B5_PREFS }; }
}
export function saveB5Prefs(prefs: B5Prefs, storage: Pick<Storage, 'setItem'> | null = globalThis.localStorage ?? null) {
  try { storage?.setItem(B5_PREFS_KEY, JSON.stringify(prefs)); return !!storage; } catch { return false; }
}

/** The rows shown, as raw numbers (blank when missing), for pasting into a spreadsheet. */
export function b5Csv(rows: B5Row[], asOf: string | null): string {
  const header = ['Symbol', 'Company', 'Last saved date', ...COLUMNS.map(c => c.label), 'Data through'];
  const lines = [header, ...rows.map(r => [r.symbol, r.name, r.date, ...COLUMNS.map(c => r[c.key]), asOf])];
  return lines.map(line => line.map(v => cell(v as string | number | null)).join(',')).join('\r\n') + '\r\n';
}

/** Tone class for a percentage cell: strength buckets by size, never a judgement. */
export function tone(v: unknown, step = 2): string {
  if (!finite(v)) return 'b5-none';
  const level = Math.min(3, Math.floor(Math.abs(v) / step) + (v === 0 ? 0 : 1));
  return v === 0 ? 'b5-flat' : `b5-${v > 0 ? 'up' : 'down'}${level}`;
}
