import type { Instrument } from './types.ts';
import { isFreshMarketSnapshot, quoteSessionKey } from './marketBreadth.ts';
import type { MarketPriceFeed } from './marketPriceFeed.ts';

/** The eleven Select Sector SPDR funds. Only saved quotes and closes are ever read for them. */
export const SECTOR_ETFS = [
  { symbol: 'XLK', sector: 'Technology' },
  { symbol: 'XLC', sector: 'Communication Services' },
  { symbol: 'XLY', sector: 'Consumer Discretionary' },
  { symbol: 'XLF', sector: 'Financials' },
  { symbol: 'XLV', sector: 'Health Care' },
  { symbol: 'XLI', sector: 'Industrials' },
  { symbol: 'XLE', sector: 'Energy' },
  { symbol: 'XLP', sector: 'Consumer Staples' },
  { symbol: 'XLU', sector: 'Utilities' },
  { symbol: 'XLB', sector: 'Materials' },
  { symbol: 'XLRE', sector: 'Real Estate' },
] as const;

export type SectorState = 'priced' | 'no-price' | 'not-tracked';
export type SectorSort = 'strongest' | 'weakest' | 'sector' | 'ticker';
export type SectorFilter = 'all' | 'advancing' | 'declining' | 'with-data' | 'missing';

export type SectorRow = {
  symbol: string;
  sector: string;
  /** Saved instrument name, when the fund is on the user's list. */
  name: string | null;
  state: SectorState;
  /** Plain-language reason a row has no bar. */
  reason: string | null;
  /** Percent change from the previous close; null whenever there is no real comparison. */
  changePct: number | null;
  close: number | null;
  previousClose: number | null;
  basis: 'snapshot' | 'daily-close' | null;
  feed: MarketPriceFeed | null;
  /** ISO timestamp for a snapshot, or YYYY-MM-DD for a daily close. */
  asOf: string | null;
  /** Market date the reading belongs to. */
  session: string | null;
  /** Snapshot inside its freshness window and on the selected feed; null for daily closes. */
  fresh: boolean | null;
  /** Priced, but from an earlier session than the newest sector reading. */
  olderSession: boolean;
};

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value);
const positive = (value: unknown): value is number => finite(value) && value > 0;

function emptyRow(symbol: string, sector: string): SectorRow {
  return { symbol, sector, name: null, state: 'not-tracked', reason: null, changePct: null, close: null, previousClose: null,
    basis: null, feed: null, asOf: null, session: null, fresh: null, olderSession: false };
}

function readSector(item: Instrument | undefined, symbol: string, sector: string, timeZone: string, now: number, selectedFeed?: MarketPriceFeed): SectorRow {
  const row = emptyRow(symbol, sector);
  if (!item) return { ...row, reason: 'Not in your tracked list' };
  row.name = item.name;
  if (!item.verified) return { ...row, reason: 'Saved, but its ticker is not confirmed yet' };
  if (item.status !== 'watching') return { ...row, reason: `Saved as “${item.status}”, so it is not being priced` };

  const quote = item.market_quote;
  if (quote && positive(quote.close) && positive(quote.previous_close) && Number.isFinite(Date.parse(quote.timestamp))) {
    return { ...row, state: 'priced', changePct: 100 * (quote.close / quote.previous_close - 1), close: quote.close,
      previousClose: quote.previous_close, basis: 'snapshot', feed: quote.feed, asOf: quote.timestamp,
      session: quoteSessionKey(quote.timestamp, timeZone),
      fresh: (selectedFeed == null || quote.feed === selectedFeed) && isFreshMarketSnapshot(quote.timestamp, timeZone, now, quote.feed) };
  }

  // Same completed-close source the rest of Folio uses when no usable snapshot exists.
  const daily = item.daily_quote === undefined ? (quote ? null : item.quote) : item.daily_quote;
  const dailyChange = (item.daily_indicators ?? item.indicators)?.daily_pct;
  if (daily?.date && positive(daily.close) && finite(dailyChange)) {
    return { ...row, state: 'priced', changePct: dailyChange, close: daily.close, basis: 'daily-close', asOf: daily.date,
      session: quoteSessionKey(daily.date, timeZone) };
  }
  const reason = quote ? 'The saved quote has no previous close to compare with'
    : daily ? 'Only one saved close, so there is no previous close to compare with'
    : 'No saved price yet';
  return { ...row, state: 'no-price', reason };
}

/** One row per sector fund, in the canonical order above, using only saved quotes and closes. */
export function buildSectorRows(instruments: Instrument[], timeZone = 'America/New_York', now = Date.now(), selectedFeed?: MarketPriceFeed): SectorRow[] {
  const bySymbol = new Map(instruments.map(item => [item.symbol.toUpperCase(), item]));
  const rows = SECTOR_ETFS.map(({ symbol, sector }) => readSector(bySymbol.get(symbol), symbol, sector, timeZone, now, selectedFeed));
  const latest = rows.flatMap(row => row.state === 'priced' && row.session ? [row.session] : []).sort().at(-1) ?? null;
  return rows.map(row => ({ ...row, olderSession: row.state === 'priced' && latest != null && row.session !== latest }));
}

const rank = (row: SectorRow) => row.state === 'priced' ? (row.olderSession ? 1 : 0) : row.state === 'no-price' ? 2 : 3;

/** Priced rows first (current session, then earlier sessions), then rows without a price; never reorders away the gaps. */
export function sortSectorRows(rows: SectorRow[], sort: SectorSort): SectorRow[] {
  const order = new Map(SECTOR_ETFS.map((item, index) => [item.symbol as string, index]));
  return rows.slice().sort((a, b) => {
    const groups = rank(a) - rank(b);
    if (groups) return groups;
    if (a.state === 'priced' && b.state === 'priced') {
      if (sort === 'strongest') return (b.changePct! - a.changePct!) || a.symbol.localeCompare(b.symbol);
      if (sort === 'weakest') return (a.changePct! - b.changePct!) || a.symbol.localeCompare(b.symbol);
      if (sort === 'sector') return a.sector.localeCompare(b.sector);
      return a.symbol.localeCompare(b.symbol);
    }
    if (sort === 'sector') return a.sector.localeCompare(b.sector);
    if (sort === 'ticker') return a.symbol.localeCompare(b.symbol);
    return (order.get(a.symbol) ?? 0) - (order.get(b.symbol) ?? 0);
  });
}

/** Display value rounded to cents of a percent; used so "−0.00%" is never classified as a loss. */
export const roundedChange = (value: number | null) => value == null || !Number.isFinite(value) ? null : Math.round(value * 100) / 100 + 0;

export function filterSectorRows(rows: SectorRow[], filter: SectorFilter): SectorRow[] {
  return rows.filter(row => {
    const change = roundedChange(row.changePct);
    if (filter === 'advancing') return row.state === 'priced' && change! > 0;
    if (filter === 'declining') return row.state === 'priced' && change! < 0;
    if (filter === 'with-data') return row.state === 'priced';
    if (filter === 'missing') return row.state !== 'priced';
    return true;
  });
}

const STEPS = [0.5, 1, 2, 3, 5, 10, 20, 50, 100];

/** Largest tick the bars are scaled to; one value so gains and losses are drawn on the same scale around zero. */
export function symmetricExtent(rows: SectorRow[]): number {
  const largest = Math.max(0, ...rows.flatMap(row => row.state === 'priced' && finite(row.changePct) ? [Math.abs(row.changePct)] : []));
  if (largest === 0) return 1;
  const step = STEPS.find(candidate => candidate >= largest);
  return step ?? Math.ceil(largest / 50) * 50;
}

export type BarGeometry = { side: 'gain' | 'loss' | 'flat'; /** Share of the half-width, 0 to 100. */ widthPct: number };

/** Half-width share for one bar. A real 0.00% change is drawn as a centre tick, never as a hidden row. */
export function barGeometry(changePct: number | null, extent: number): BarGeometry | null {
  if (changePct == null || !Number.isFinite(changePct) || !(extent > 0)) return null;
  const rounded = roundedChange(changePct)!;
  if (rounded === 0) return { side: 'flat', widthPct: 0 };
  const share = Math.min(100, Math.abs(changePct) / extent * 100);
  return { side: rounded > 0 ? 'gain' : 'loss', widthPct: Math.max(share, 1) };
}

export type SectorSummary = {
  session: string | null;
  priced: number;
  total: number;
  advancing: number;
  declining: number;
  unchanged: number;
  /** Equal-weighted mean of the current-session sector readings; not a cap-weighted index. */
  average: number | null;
  strongest: SectorRow | null;
  weakest: SectorRow | null;
  spread: number | null;
  olderSession: number;
  noPrice: number;
  notTracked: number;
};

export function summarizeSectors(rows: SectorRow[]): SectorSummary {
  const current = rows.filter(row => row.state === 'priced' && !row.olderSession);
  const values = current.map(row => roundedChange(row.changePct)!);
  const ranked = current.slice().sort((a, b) => b.changePct! - a.changePct!);
  const strongest = ranked[0] ?? null, weakest = ranked.at(-1) ?? null;
  return {
    session: current[0]?.session ?? null,
    priced: current.length, total: rows.length,
    advancing: values.filter(value => value > 0).length,
    declining: values.filter(value => value < 0).length,
    unchanged: values.filter(value => value === 0).length,
    average: current.length ? current.reduce((sum, row) => sum + row.changePct!, 0) / current.length : null,
    strongest, weakest,
    spread: strongest && weakest ? strongest.changePct! - weakest.changePct! : null,
    olderSession: rows.filter(row => row.olderSession).length,
    noPrice: rows.filter(row => row.state === 'no-price').length,
    notTracked: rows.filter(row => row.state === 'not-tracked').length,
  };
}

export function formatChange(value: number | null): string {
  const rounded = roundedChange(value);
  if (rounded == null) return '—';
  return `${rounded > 0 ? '+' : ''}${rounded.toFixed(2)}%`;
}

export function describeSectorRow(row: SectorRow): string {
  const name = `${row.symbol}, ${row.sector}`;
  if (row.state !== 'priced') return `${name}: no price data. ${row.reason ?? ''}`.trim();
  const basis = row.basis === 'snapshot' ? 'saved quote' : 'daily close';
  return `${name}: ${formatChange(row.changePct)} from the previous close, ${basis} on ${row.session}${row.olderSession ? ', from an earlier session' : ''}`;
}

function cell(value: string | number | null | undefined) {
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : '';
  let text = String(value ?? '');
  if (/^\s*[=+\-@]/.test(text)) text = `'${text}`;
  return `"${text.replaceAll('"', '""')}"`;
}

/** CSV of exactly the rows given (blank cells where there is no data, never zeros). */
export function sectorBreakdownCsv(rows: SectorRow[], exportedAt: string): string {
  const header = ['Symbol', 'Sector', 'State', 'Change from previous close %', 'Price', 'Previous close', 'Basis', 'Feed', 'As of', 'Market date', 'Note', 'Exported at'];
  const lines = [header, ...rows.map(row => [row.symbol, row.sector, row.state === 'priced' ? (row.olderSession ? 'priced (earlier session)' : 'priced') : row.state,
    row.changePct == null ? '' : Number(row.changePct.toFixed(4)), row.close ?? '', row.previousClose ?? '', row.basis ?? '', row.feed ?? '', row.asOf ?? '', row.session ?? '', row.reason ?? '', exportedAt])];
  return lines.map(line => line.map(cell).join(',')).join('\r\n') + '\r\n';
}
