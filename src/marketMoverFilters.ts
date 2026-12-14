import { isFreshQuote } from './marketBreadth.ts';
import type { MarketPriceFeed } from './marketPriceFeed.ts';
import type { Instrument } from './types';

const STORAGE_KEY = 'folio-market-mover-filters-v1';

export type MarketMoverFilters = {
  query: string;
  group: string;
  minMove: 0 | 1 | 2 | 5;
  quoteMode: 'all' | 'fresh' | 'close';
  sort: 'largest' | 'smallest' | 'ticker';
  limit: 4 | 8 | 10;
};

export const DEFAULT_MARKET_MOVER_FILTERS: MarketMoverFilters = {
  query: '', group: '', minMove: 0, quoteMode: 'all', sort: 'largest', limit: 8,
};

export function readMarketMoverFilters(): MarketMoverFilters {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
    if (!value || typeof value !== 'object' || Array.isArray(value)) return { ...DEFAULT_MARKET_MOVER_FILTERS };
    const raw = value as Record<string, unknown>;
    return {
      query: typeof raw.query === 'string' ? raw.query.slice(0, 100) : '',
      group: typeof raw.group === 'string' ? raw.group.slice(0, 100) : '',
      minMove: [0, 1, 2, 5].includes(raw.minMove as number) ? raw.minMove as MarketMoverFilters['minMove'] : 0,
      quoteMode: raw.quoteMode === 'fresh' || raw.quoteMode === 'close' ? raw.quoteMode : 'all',
      sort: raw.sort === 'smallest' || raw.sort === 'ticker' ? raw.sort : 'largest',
      limit: [4, 8, 10].includes(raw.limit as number) ? raw.limit as MarketMoverFilters['limit'] : 8,
    };
  } catch {
    return { ...DEFAULT_MARKET_MOVER_FILTERS };
  }
}

export function saveMarketMoverFilters(filters: MarketMoverFilters) {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(filters)); return true; }
  catch { return false; }
}

/** Filters only confirmed names from the selected market session. */
export function filterMarketMovers(
  instruments: Instrument[],
  filters: MarketMoverFilters,
  timeZone: string,
  now = Date.now(),
  selectedFeed?: MarketPriceFeed,
) {
  const query = filters.query.trim().toLocaleLowerCase();
  const rows = instruments.filter(item => {
    if (filters.group && !item.groups.includes(filters.group)) return false;
    if (query && !`${item.symbol} ${item.name}`.toLocaleLowerCase().includes(query)) return false;
    const move = item.indicators.daily_pct;
    if (typeof move !== 'number' || !Number.isFinite(move) || Math.abs(move) < filters.minMove) return false;
    const quote = item.market_quote;
    if (filters.quoteMode === 'close' && quote) return false;
    if (filters.quoteMode === 'fresh' && (!quote || (selectedFeed != null && quote.feed !== selectedFeed) || !isFreshQuote(quote, timeZone, now))) return false;
    return true;
  });
  rows.sort((left, right) => {
    if (filters.sort === 'ticker') return left.symbol.localeCompare(right.symbol);
    const difference = Math.abs(right.indicators.daily_pct ?? 0) - Math.abs(left.indicators.daily_pct ?? 0);
    return (filters.sort === 'smallest' ? -difference : difference) || left.symbol.localeCompare(right.symbol);
  });
  return rows.slice(0, filters.limit);
}
