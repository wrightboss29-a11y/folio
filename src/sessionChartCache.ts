import type { Bar } from './types.ts';

export type ChartFetchResult = { feed: string; bars: Record<string, Bar[]> };
export type ChartFetcher = (symbols: string[]) => Promise<ChartFetchResult>;
export type ChartEntry = { feed: string; bars: Bar[]; fetchedAt: number };
export type ChartStatus = 'idle' | 'loading' | 'ready' | 'stale' | 'error';

type Options = {
  fetcher: ChartFetcher;
  now?: () => number;
  /** A saved answer younger than this is reused instead of asking the service again. */
  ttlMs?: number;
  /** Symbols asked for within this window share one request. */
  batchDelayMs?: number;
  /** The service accepts at most 25 tickers per request. */
  chunkSize?: number;
  /** After a failed request the same ticker is not retried for this long unless forced. */
  failureBackoffMs?: number;
  maxEntries?: number;
};

type Waiter = { resolve: () => void };

export const SYMBOL_PATTERN = /^[A-Z][A-Z0-9.-]{0,9}$/;

/**
 * Shared, de-duplicating store for intraday session bars.
 * - Many components may ask for the same ticker; only one request per ticker is in flight.
 * - Requests made close together are merged and split into batches of at most `chunkSize`.
 * - A failed refresh keeps the last good bars; a ticker that has never loaded reports `error`.
 */
export function createSessionChartCache(options: Options) {
  const now = options.now ?? Date.now;
  const ttl = options.ttlMs ?? 45_000;
  const delay = options.batchDelayMs ?? 40;
  const chunkSize = Math.max(1, options.chunkSize ?? 25);
  const backoff = options.failureBackoffMs ?? 10_000;
  const maxEntries = options.maxEntries ?? 200;
  const entries = new Map<string, ChartEntry>();
  const failures = new Map<string, number>();
  const pending = new Map<string, Promise<void>>();
  const waiters = new Map<string, Waiter>();
  const queued = new Set<string>();
  const listeners = new Set<() => void>();
  const stats = { requests: 0, symbolsRequested: 0, reused: 0 };
  let version = 0;
  let timer: ReturnType<typeof setTimeout> | null = null;

  const changed = () => { version += 1; for (const listener of [...listeners]) listener(); };

  function settle(symbols: string[]) {
    for (const symbol of symbols) { waiters.get(symbol)?.resolve(); waiters.delete(symbol); pending.delete(symbol); }
  }

  async function runChunk(chunk: string[]) {
    stats.requests += 1;
    stats.symbolsRequested += chunk.length;
    try {
      const result = await options.fetcher(chunk);
      const stamp = now();
      for (const symbol of chunk) {
        const bars = result?.bars?.[symbol];
        entries.delete(symbol);
        entries.set(symbol, { feed: String(result?.feed ?? ''), bars: Array.isArray(bars) ? bars : [], fetchedAt: stamp });
        failures.delete(symbol);
      }
      while (entries.size > maxEntries) entries.delete(entries.keys().next().value!);
    } catch {
      const stamp = now();
      for (const symbol of chunk) failures.set(symbol, stamp);
    }
    settle(chunk);
    changed();
  }

  function flush() {
    timer = null;
    const symbols = [...queued].sort();
    queued.clear();
    for (let index = 0; index < symbols.length; index += chunkSize) void runChunk(symbols.slice(index, index + chunkSize));
  }

  function isFresh(symbol: string, feed: string | undefined, force: boolean) {
    if (force) return false;
    const entry = entries.get(symbol);
    if (!entry || now() - entry.fetchedAt >= ttl) return false;
    // A different feed than expected is refetched, but not in a tight loop.
    return !(feed && entry.feed !== feed && now() - entry.fetchedAt > 3000);
  }

  /** Ask for tickers. Resolves when every one of them has been answered (or has failed). */
  function request(symbols: string[], opts: { feed?: string; force?: boolean } = {}): Promise<void> {
    const wanted: Promise<void>[] = [];
    let scheduled = false;
    for (const symbol of new Set(symbols.map(item => item.trim().toUpperCase()).filter(item => SYMBOL_PATTERN.test(item)))) {
      const inFlight = pending.get(symbol);
      if (inFlight) { stats.reused += 1; wanted.push(inFlight); continue; }
      if (isFresh(symbol, opts.feed, !!opts.force)) { stats.reused += 1; continue; }
      const failedAt = failures.get(symbol);
      if (!opts.force && failedAt != null && now() - failedAt < backoff) continue;
      const promise = new Promise<void>(resolve => { waiters.set(symbol, { resolve }); });
      pending.set(symbol, promise);
      queued.add(symbol);
      wanted.push(promise);
      scheduled = true;
    }
    if (scheduled) { if (timer == null) timer = setTimeout(flush, delay); changed(); }
    return Promise.all(wanted).then(() => undefined);
  }

  function status(symbol: string): ChartStatus {
    const key = symbol.toUpperCase();
    const entry = entries.get(key);
    // Last good bars are kept when a refresh fails; say so instead of presenting them as current.
    if (entry) return (failures.get(key) ?? -1) > entry.fetchedAt ? 'stale' : 'ready';
    if (pending.has(key)) return 'loading';
    return failures.has(key) ? 'error' : 'idle';
  }

  /** Last good entry, if any. When `feed` is given, bars saved for another feed are never returned. */
  function read(symbol: string, feed?: string): ChartEntry | undefined {
    const entry = entries.get(symbol.toUpperCase());
    return entry && (!feed || entry.feed === feed) ? entry : undefined;
  }

  return {
    request, status, read,
    refreshing: (symbol: string) => pending.has(symbol.toUpperCase()),
    subscribe(listener: () => void) { listeners.add(listener); return () => { listeners.delete(listener); }; },
    getVersion: () => version,
    stats: () => ({ ...stats }),
    clear() { entries.clear(); failures.clear(); changed(); },
  };
}

export type SessionChartCache = ReturnType<typeof createSessionChartCache>;
