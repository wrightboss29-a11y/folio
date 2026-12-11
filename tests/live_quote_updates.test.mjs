import test from 'node:test';
import assert from 'node:assert/strict';
import { mergeLiveQuoteUpdates } from '../src/liveQuoteUpdates.ts';

const instrument = {
  symbol: 'NVDA',
  position: { quantity: 10, avg_cost: 100 },
  metrics: { value: 1200, unrealized: 200, unrealized_pct: 20, day_change: 50, weight: 1 },
  indicators: { daily_pct: 4.5 },
  quote: { date: '2026-01-08', close: 120, volume: 5_000_000, source: 'daily', updated_at: '2026-01-08T21:00:00Z' },
  market_quote: null,
};
const live = { symbol: 'NVDA', close: 125, previous_close: null, open: null, high: null, low: null, volume: null, timestamp: '2026-01-09T15:00:00Z', feed: 'iex', updated_at: '2026-01-09T15:00:01Z' };

test('a live quote with no previous close does not keep an old day change beside the new price', () => {
  const [next] = mergeLiveQuoteUpdates({ instruments: [instrument] }, { NVDA: live }).instruments;
  assert.equal(next.metrics.value, 1250);
  assert.equal(next.metrics.day_change, null);
});

test('a live quote with no volume keeps the saved bar volume instead of showing 0', () => {
  const [next] = mergeLiveQuoteUpdates({ instruments: [instrument] }, { NVDA: live }).instruments;
  assert.equal(next.quote.volume, 5_000_000);
});

test('a live quote with a previous close recomputes the day change from it', () => {
  const [next] = mergeLiveQuoteUpdates({ instruments: [instrument] }, { NVDA: { ...live, previous_close: 120, volume: 7 } }).instruments;
  assert.equal(next.metrics.day_change, 50);
  assert.equal(next.quote.volume, 7);
});
