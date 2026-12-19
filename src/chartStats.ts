import type { Bar, Instrument } from './types.ts';
import { quoteSessionKey } from './marketBreadth.ts';
import type { MarketPriceFeed } from './marketPriceFeed.ts';

type Quote = NonNullable<Instrument['market_quote']>;
export type StatSource = 'snapshot' | 'minute-bars' | 'daily-bar';
export type Stat = { value: number | null; source: StatSource | null };
export type KeyStats = {
  view: 'intraday' | 'daily';
  /** Market date the figures belong to. */
  day: string | null;
  /** Timestamp (intraday) or date (daily) of the price. */
  asOf: string | null;
  feed: MarketPriceFeed | null;
  price: Stat;
  previousClose: Stat & { asOf: string | null };
  change: number | null;
  changePct: number | null;
  open: Stat;
  high: Stat;
  low: Stat;
  volume: Stat;
};

const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value);
const price = (value: unknown): value is number => finite(value) && value > 0;
const none: Stat = { value: null, source: null };
const stat = (value: number | null | undefined, source: StatSource): Stat => value == null ? none : { value, source };

export function validBars(bars: Bar[]): Bar[] {
  return bars.filter(bar => finite(bar.close) && bar.close > 0 && !!bar.date).slice().sort((a, b) => a.date.localeCompare(b.date));
}

/** Only the newest market day of a minute-bar series; the service may hold several days. */
export function latestSession(bars: Bar[], timeZone = 'America/New_York'): { day: string | null; bars: Bar[] } {
  const ordered = validBars(bars);
  if (!ordered.length) return { day: null, bars: [] };
  const day = quoteSessionKey(ordered[ordered.length - 1].date, timeZone);
  return { day, bars: ordered.filter(bar => quoteSessionKey(bar.date, timeZone) === day) };
}

/** Close before `day`: the saved snapshot's own previous close if it is for that day, else the last daily close before it. */
export function previousCloseFor(day: string | null, daily: Bar[], quote: Quote | null | undefined, timeZone = 'America/New_York'): (Stat & { asOf: string | null }) {
  if (!day) return { ...none, asOf: null };
  if (quote && quoteSessionKey(quote.timestamp, timeZone) === day && price(quote.previous_close)) return { value: quote.previous_close, source: 'snapshot', asOf: null };
  const before = validBars(daily).filter(bar => quoteSessionKey(bar.date, timeZone) < day).at(-1);
  return before ? { value: before.close, source: 'daily-bar', asOf: before.date } : { ...none, asOf: null };
}

const allFinite = (bars: Bar[], key: 'open' | 'high' | 'low') => bars.length > 0 && bars.every(bar => price(bar[key]));

/**
 * Key figures for what the chart shows. Each figure says where it came from, and a figure that
 * cannot be read from saved data is null rather than guessed from other fields.
 * `shown` is the visible bar series (latest session for intraday, the selected range for daily).
 */
export function computeKeyStats(view: 'intraday' | 'daily', shown: Bar[], daily: Bar[], quote: Quote | null | undefined, timeZone = 'America/New_York'): KeyStats {
  const bars = validBars(shown);
  if (view === 'daily') {
    const last = bars.at(-1);
    const all = validBars(daily);
    const prior = last ? all.filter(bar => bar.date < last.date).at(-1) : undefined;
    const previous = prior ? { value: prior.close, source: 'daily-bar' as const, asOf: prior.date } : { ...none, asOf: null };
    const change = last && prior ? last.close - prior.close : null;
    return {
      view, day: last?.date ?? null, asOf: last?.date ?? null, feed: null,
      price: last ? stat(last.close, 'daily-bar') : none, previousClose: previous,
      change, changePct: change != null ? change / prior!.close * 100 : null,
      open: stat(price(last?.open) ? last!.open : null, 'daily-bar'), high: stat(price(last?.high) ? last!.high : null, 'daily-bar'),
      low: stat(price(last?.low) ? last!.low : null, 'daily-bar'), volume: stat(finite(last?.volume) && last!.volume >= 0 ? last!.volume : null, 'daily-bar'),
    };
  }
  const last = bars.at(-1);
  const day = last ? quoteSessionKey(last.date, timeZone) : quote ? quoteSessionKey(quote.timestamp, timeZone) : null;
  const q = quote && day && quoteSessionKey(quote.timestamp, timeZone) === day && Number.isFinite(Date.parse(quote.timestamp)) ? quote : null;
  const useQuotePrice = !!q && price(q.close) && (!last || Date.parse(q.timestamp) >= Date.parse(last.date));
  const current = useQuotePrice ? stat(q!.close, 'snapshot') : last ? stat(last.close, 'minute-bars') : none;
  const previous = previousCloseFor(day, daily, q, timeZone);
  const change = current.value != null && previous.value != null ? current.value - previous.value : null;
  const sum = bars.every(bar => finite(bar.volume) && bar.volume >= 0) && bars.length ? bars.reduce((total, bar) => total + bar.volume, 0) : null;
  return {
    view, day, asOf: useQuotePrice ? q!.timestamp : last?.date ?? null, feed: q?.feed ?? null,
    price: current, previousClose: previous, change, changePct: change != null ? change / previous.value! * 100 : null,
    open: price(q?.open) ? stat(q!.open, 'snapshot') : stat(bars.length && price(bars[0].open) ? bars[0].open! : null, 'minute-bars'),
    high: price(q?.high) ? stat(q!.high, 'snapshot') : stat(allFinite(bars, 'high') ? Math.max(...bars.map(bar => bar.high!)) : null, 'minute-bars'),
    low: price(q?.low) ? stat(q!.low, 'snapshot') : stat(allFinite(bars, 'low') ? Math.min(...bars.map(bar => bar.low!)) : null, 'minute-bars'),
    volume: finite(q?.volume) && q!.volume! >= 0 ? stat(q!.volume, 'snapshot') : stat(sum, 'minute-bars'),
  };
}

function cell(value: string | number | null | undefined) {
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : '';
  let text = String(value ?? '');
  if (/^\s*[=+\-@]/.test(text)) text = `'${text}`;
  return `"${text.replaceAll('"', '""')}"`;
}

/** CSV of exactly the bars given, with blanks (never zeros) where a field was not saved. */
export function barsCsv(bars: Bar[], symbol: string, range: string, timeZone = 'America/New_York'): string {
  // One formatter per export, not one per bar: a long export has thousands of bars. An unknown zone leaves the local-time column blank.
  let format: Intl.DateTimeFormat | null = null;
  try { format = new Intl.DateTimeFormat('en-CA', { timeZone, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }); } catch { /* blank column */ }
  const local = (value: string) => {
    if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
    const date = new Date(value);
    if (!format || !Number.isFinite(date.getTime())) return '';
    return format.format(date).replace(',', '');
  };
  const lines = [['Symbol', 'Range', 'Date or time (saved)', `Local time (${timeZone})`, 'Open', 'High', 'Low', 'Close', 'Volume', 'Source']];
  for (const bar of bars) lines.push([symbol, range, bar.date, local(bar.date), finite(bar.open) ? bar.open : '', finite(bar.high) ? bar.high : '', finite(bar.low) ? bar.low : '', bar.close, finite(bar.volume) ? bar.volume : '', bar.source ?? ''] as never);
  return lines.map(line => line.map(cell).join(',')).join('\r\n') + '\r\n';
}
