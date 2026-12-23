/**
 * Small keyed cache for read-only requests: callers asking for the same key at the same time
 * share one request, and a recent answer is reused. Failures are never cached.
 */
export function createRequestCache<T>(load: (key: string) => Promise<T>, options: { ttlMs?: number; maxEntries?: number; now?: () => number } = {}) {
  const ttl = options.ttlMs ?? 20_000;
  const maxEntries = options.maxEntries ?? 64;
  const now = options.now ?? Date.now;
  const entries = new Map<string, { until: number; promise: Promise<T>; settled: boolean }>();
  const stats = { loads: 0, shared: 0 };
  return {
    get(key: string, force = false): Promise<T> {
      const existing = entries.get(key);
      if (existing && !force && (!existing.settled || existing.until > now())) { stats.shared += 1; return existing.promise; }
      stats.loads += 1;
      const entry = { until: Infinity, settled: false, promise: undefined as unknown as Promise<T> };
      entry.promise = load(key).then(value => { entry.settled = true; entry.until = now() + ttl; return value; }, error => {
        if (entries.get(key) === entry) entries.delete(key);
        throw error;
      });
      entries.delete(key);
      entries.set(key, entry);
      while (entries.size > maxEntries) entries.delete(entries.keys().next().value!);
      return entry.promise;
    },
    invalidate(key?: string) { if (key == null) entries.clear(); else entries.delete(key); },
    stats: () => ({ ...stats }),
  };
}
