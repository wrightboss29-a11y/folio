import { marketPriceFeedInfo } from './marketPriceFeed.ts';
import type { MarketQuote, Snapshot } from './types';

export function mergeLiveQuoteUpdates(snapshot: Snapshot, updates: Record<string, MarketQuote>): Snapshot {
  let changed = false;
  const instruments = snapshot.instruments.map(instrument => {
    const quote = updates[instrument.symbol];
    if (!quote || quote.symbol !== instrument.symbol || !Number.isFinite(quote.close) || quote.close <= 0) return instrument;
    const current = instrument.market_quote;
    const incomingTime = Date.parse(quote.timestamp);
    const currentTime = current ? Date.parse(current.timestamp) : Number.NEGATIVE_INFINITY;
    if (!Number.isFinite(incomingTime)) return instrument;
    if (current && current.feed === quote.feed && Number.isFinite(currentTime) && incomingTime < currentTime) return instrument;
    if (current && current.feed !== quote.feed) {
      const incomingUpdateTime = Date.parse(quote.updated_at);
      const currentUpdateTime = Date.parse(current.updated_at);
      if (!Number.isFinite(incomingUpdateTime) || Number.isFinite(currentUpdateTime) && incomingUpdateTime < currentUpdateTime) return instrument;
    }

    const baseline = quote.previous_close != null && quote.previous_close > 0 ? quote.previous_close : null;
    const quantity = instrument.position?.quantity ?? 0;
    const averageCost = instrument.position?.avg_cost ?? 0;
    const metrics = instrument.position ? {
      ...(instrument.metrics || { value: null, unrealized: null, unrealized_pct: null, day_change: null, weight: null }),
      value: quantity * quote.close,
      unrealized: averageCost > 0 ? quantity * (quote.close - averageCost) : null,
      unrealized_pct: averageCost > 0 ? (quote.close / averageCost - 1) * 100 : null,
      day_change: baseline == null ? null : quantity * (quote.close - baseline),
    } : instrument.metrics;
    changed = true;
    return {
      ...instrument,
      market_quote: quote,
      quote: {
        date: quote.timestamp,
        close: quote.close,
        volume: quote.volume ?? instrument.quote?.volume ?? 0, // a live quote without volume keeps the saved bar's figure
        source: marketPriceFeedInfo(quote.feed).barSource,
        updated_at: quote.updated_at,
      },
      indicators: {
        ...instrument.indicators,
        daily_pct: baseline == null ? instrument.indicators.daily_pct : (quote.close / baseline - 1) * 100,
      },
      metrics,
    };
  });
  return changed ? { ...snapshot, instruments } : snapshot;
}
