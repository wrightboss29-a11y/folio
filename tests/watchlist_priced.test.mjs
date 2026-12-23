import test from 'node:test';
import assert from 'node:assert/strict';
import { WATCHLIST_FILTERS, hasPrice, selectWatchlist } from '../src/watchlistUtils.ts';

test('watchlist "Has a price reading" keeps only names with a saved price and skips sold history', () => {
  const items = [
    { symbol: 'AAA', name: 'A', status: 'watching', verified: true, quote: { close: 10 }, indicators: {} },
    { symbol: 'BBB', name: 'B', status: 'watching', verified: false, quote: null, indicators: {} },
    { symbol: 'CCC', name: 'C', status: 'watching', verified: true, quote: null, market_quote: { close: 5 }, indicators: {} },
    { symbol: 'DDD', name: 'D', status: 'sold', verified: true, quote: { close: 7 }, indicators: {} },
    { symbol: 'EEE', name: 'E', status: 'watching', verified: true, quote: { close: Number.NaN }, indicators: {} },
  ];
  assert.ok(WATCHLIST_FILTERS.includes('priced'));
  assert.deepEqual(items.filter(hasPrice).map(i => i.symbol), ['AAA', 'CCC', 'DDD']);
  assert.deepEqual(selectWatchlist(items, 'priced', 'default').map(i => i.symbol), ['AAA', 'CCC']);
});
