import { request } from './api';
import { createRequestCache } from './requestCache';
import type { Bar } from './types';

/** Shared by every chart so opening, closing and reopening the same company does not repeat identical requests. */
export const dailyBarsCache = createRequestCache(symbol => request<{ bars: Bar[] }>('/api/history/' + encodeURIComponent(symbol)), { ttlMs: 20_000 });
export const intradayBarsCache = createRequestCache(symbol => request<{ bars: Bar[] }>('/api/intraday/' + encodeURIComponent(symbol)), { ttlMs: 20_000 });
