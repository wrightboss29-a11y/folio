import { useEffect, useRef, useSyncExternalStore } from 'react';
import { request } from './api';
import { createSessionChartCache, type ChartStatus } from './sessionChartCache';
import type { Bar } from './types';

/** One shared store for every intraday sparkline, so a ticker is fetched once however many lists show it. */
export const sessionCharts = createSessionChartCache({
  fetcher: symbols => request('/api/market-screen/charts?' + new URLSearchParams({ symbols: symbols.join(',') })),
});

export type SessionBars = { barsFor: (symbol: string) => Bar[]; statusFor: (symbol: string) => ChartStatus };

/**
 * Intraday bars for the given tickers. `feed` hides bars saved for another price feed;
 * a changed `refreshToken` forces a new request. Refreshes every minute while the page is visible.
 */
export function useSessionBars(symbols: string[], opts: { feed?: string; refreshToken?: number; enabled?: boolean } = {}): SessionBars {
  useSyncExternalStore(sessionCharts.subscribe, sessionCharts.getVersion);
  const { feed, refreshToken = 0, enabled = true } = opts;
  const key = symbols.join(',');
  const lastToken = useRef(refreshToken);
  useEffect(() => {
    if (!enabled || !key) return;
    const list = key.split(',');
    const force = lastToken.current !== refreshToken;
    lastToken.current = refreshToken;
    void sessionCharts.request(list, { feed, force });
    const timer = window.setInterval(() => { if (!document.hidden) void sessionCharts.request(list, { feed }); }, 60_000);
    return () => window.clearInterval(timer);
  }, [key, feed, refreshToken, enabled]);
  return {
    barsFor: symbol => sessionCharts.read(symbol, feed)?.bars ?? [],
    // A ticker answered for a different feed counts as loaded with nothing to show for this feed.
    statusFor: symbol => sessionCharts.status(symbol),
  };
}
