import type { Instrument } from './types';

export type WatchlistFilter = 'all' | 'priced' | 'verified' | 'unverified' | 'sold' | 'gainers' | 'decliners' | 'oversold' | 'overbought';
export type WatchlistSort = 'default' | 'symbol' | 'name' | 'price_high' | 'price_low' | 'move_high' | 'move_low' | 'rsi_low' | 'rsi_high';

export const WATCHLIST_FILTERS: readonly WatchlistFilter[] = ['all', 'priced', 'verified', 'unverified', 'sold', 'gainers', 'decliners', 'oversold', 'overbought'];
export const WATCHLIST_SORTS: readonly WatchlistSort[] = ['default', 'symbol', 'name', 'price_high', 'price_low', 'move_high', 'move_low', 'rsi_low', 'rsi_high'];

export const screenMetrics = [
  ['daily_pct', 'Daily change (%)'], ['rsi14', 'RSI (14)'],
  ['return21_pct', '21-session return (%)'], ['return63_pct', '63-session return (%)'],
  ['range52_pct', '52-week range position (%)'], ['vs_sma252_pct', 'Vs. 52-week average (%)'],
  ['volatility20_pct', '20-session volatility (%)'], ['atr14_pct', 'ATR / price (%)'],
  ['drawdown20', '20-session drawdown (%)'], ['adx14', 'ADX (14)'],
] as const;
export type ScreenMetric = typeof screenMetrics[number][0];
export type ScreenComparison = 'above' | 'at_least' | 'below' | 'at_most';
export type CustomScreen = { metric: ScreenMetric; comparison: ScreenComparison; threshold: string };

/** A saved price reading exists (connected quote or daily close); dates may still be stale. */
export const hasPrice = (item: Instrument) => [item.market_quote?.close, item.quote?.close].some(value => value != null && Number.isFinite(value));

export function selectWatchlist(items: Instrument[], filter: WatchlistFilter, sort: WatchlistSort, screen?: CustomScreen | null): Instrument[] {
  const selected = items.filter(item => {
    const move = item.indicators.daily_pct, rsi = item.indicators.rsi14;
    if (screen && screen.threshold.trim() !== '') {
      const threshold = Number(screen.threshold);
      const value = item.indicators[screen.metric];
      if (!Number.isFinite(threshold) || value == null || !Number.isFinite(value)) return false;
      if (screen.comparison === 'above' && !(value > threshold)) return false;
      if (screen.comparison === 'at_least' && !(value >= threshold)) return false;
      if (screen.comparison === 'below' && !(value < threshold)) return false;
      if (screen.comparison === 'at_most' && !(value <= threshold)) return false;
    }
    if (filter === 'priced') return item.status !== 'sold' && hasPrice(item);
    if (filter === 'verified') return item.status === 'watching' && item.verified;
    if (filter === 'unverified') return !item.verified && item.status !== 'sold';
    if (filter === 'sold') return item.status === 'sold';
    if (filter === 'gainers') return item.status === 'watching' && item.verified && move != null && Number.isFinite(move) && move >= 1.5;
    if (filter === 'decliners') return item.status === 'watching' && item.verified && move != null && Number.isFinite(move) && move <= -1.5;
    if (filter === 'oversold') return item.status === 'watching' && item.verified && rsi != null && Number.isFinite(rsi) && rsi <= 35;
    if (filter === 'overbought') return item.status === 'watching' && item.verified && rsi != null && Number.isFinite(rsi) && rsi >= 65;
    return true;
  });
  if (sort === 'default') return selected;
  if (sort === 'symbol' || sort === 'name') return selected.sort((a, b) => a[sort].localeCompare(b[sort]) || a.symbol.localeCompare(b.symbol));
  const metric = (item: Instrument) => sort.startsWith('price') ? item.quote?.close : sort.startsWith('move') ? item.indicators.daily_pct : item.indicators.rsi14;
  const descending = sort.endsWith('high');
  return selected.sort((a, b) => {
    const left = metric(a), right = metric(b);
    const hasLeft = left != null && Number.isFinite(left), hasRight = right != null && Number.isFinite(right);
    if (!hasLeft || !hasRight) return hasLeft === hasRight ? a.symbol.localeCompare(b.symbol) : hasLeft ? -1 : 1;
    return (descending ? right! - left! : left! - right!) || a.symbol.localeCompare(b.symbol);
  });
}

function cell(value: string | number | null | undefined) {
  if (value == null || (typeof value === 'number' && !Number.isFinite(value))) return '';
  let text = String(value);
  if (typeof value === 'string' && /^[\s\u0000-\u001f]*[=+\-@]/.test(text)) text = `'${text}`;
  return `"${text.replaceAll('"', '""')}"`;
}

/** Column titles are ours, so they skip the formula guard (it would turn "+DI 14" into "'+DI 14"). */
const title = (value: string) => `"${value.replaceAll('"', '""')}"`;

/** Every Technicals reading as shown in the table. A reading the service could not compute stays an empty cell. */
export function technicalsCsv(items: Instrument[]) {
  const ind = (item: Instrument, key: string) => item.indicators?.[key];
  const keys: [string, string][] = [['RSI 14', 'rsi14'], ['MACD', 'macd'], ['MACD signal', 'macd_signal'], ['SMA 20', 'sma20'], ['SMA 50', 'sma50'], ['52-week average', 'sma252'], ['Vs 52-week average %', 'vs_sma252_pct'], ['52-week range %', 'range52_pct'], ['21-session return %', 'return21_pct'], ['63-session return %', 'return63_pct'], ['20-session annualized volatility %', 'volatility20_pct'], ['ATR 14 / price %', 'atr14_pct'], ['Bollinger %B', 'bb_pct_b20'], ['Bollinger width %', 'bb_width20_pct'], ['ADX 14', 'adx14'], ['+DI 14', 'di_plus14'], ['-DI 14', 'di_minus14'], ['20-session drawdown %', 'drawdown20']];
  const rows: (string | number | null | undefined)[][] = [['Symbol', 'Name', ...keys.map(([label]) => label)]];
  for (const item of items) rows.push([item.symbol, item.name, ...keys.map(([, key]) => ind(item, key))]);
  return '\ufeff' + rows.map((row, r) => row.map(r ? cell : v => title(String(v))).join(',')).join('\r\n') + '\r\n';
}

export function watchlistCsv(items: Instrument[]) {
  const rows: (string | number | null | undefined)[][] = [['Symbol', 'Name', 'Groups', 'Status', 'Identity verified', 'Price USD', 'Price source', 'Price timestamp', 'Day change %', 'RSI 14', '52-week range %', '21-session return %']];
  for (const item of items) rows.push([item.symbol, item.name, item.groups.join('; '), item.status, item.verified ? 'Yes' : 'No', item.quote?.close, item.market_quote?.feed || item.quote?.source, item.market_quote?.timestamp || item.quote?.date, item.indicators.daily_pct, item.indicators.rsi14, item.indicators.range52_pct, item.indicators.return21_pct]);
  return '\ufeff' + rows.map(row => row.map(cell).join(',')).join('\r\n') + '\r\n';
}
