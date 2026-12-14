import test from 'node:test';
import assert from 'node:assert/strict';
import { sortHeatmapRows } from '../src/marketHeatmapSort.ts';
import { filterMarketMovers, DEFAULT_MARKET_MOVER_FILTERS } from '../src/marketMoverFilters.ts';
import { quoteSessionKey } from '../src/marketBreadth.ts';
import { formatShortTime, formatShortDateTime } from '../src/marketTime.ts';
import { barsCsv } from '../src/chartStats.ts';
import { zoomRange } from '../src/chartPrefs.ts';

// Hand-built TEST rows, not market data.
test('heatmap order: missing readings last in both directions, ties by ticker', () => {
  const t = (symbol, value, date = 'D') => ({ item: { symbol }, date, value });
  const rows = [t('Z', null), t('B', 2), t('A', -2), t('Y', 9, 'OLD'), t('C', 1), t('X', null)];
  assert.deepEqual(sortHeatmapRows(rows, 'largest', 'D').map(r => r.item.symbol), ['A', 'B', 'C', 'X', 'Y', 'Z']);
  assert.deepEqual(sortHeatmapRows(rows, 'smallest', 'D').map(r => r.item.symbol), ['C', 'A', 'B', 'X', 'Y', 'Z']);
  assert.equal(rows[0].item.symbol, 'Z');  // input left untouched
});

test('mover filters drop non-finite moves and break ties by ticker', () => {
  const inst = (symbol, daily_pct) => ({ symbol, name: symbol, groups: [], indicators: { daily_pct }, market_quote: null });
  const out = filterMarketMovers([inst('B', 3), inst('N', NaN), inst('A', -3), inst('C', 1)], { ...DEFAULT_MARKET_MOVER_FILTERS, minMove: 1 }, 'America/New_York', 0);
  assert.deepEqual(out.map(r => r.symbol), ['A', 'B', 'C']);
});

test('session key and clock labels survive an unknown time zone', () => {
  assert.equal(quoteSessionKey('2026-03-06T03:00:00Z', 'America/New_York'), '2026-03-05');
  assert.equal(quoteSessionKey('2026-03-06T03:00:00Z', 'Not/AZone'), '2026-03-05');  // falls back to market time
  assert.equal(formatShortTime('2026-03-06T15:45:00Z', 'America/New_York'), '10:45 AM');
  assert.match(formatShortTime('2026-03-06T15:45:00Z', 'Not/AZone'), /\d{1,2}:\d{2}/);
  assert.equal(formatShortTime('garbage', 'UTC'), 'Time unavailable');
  assert.match(formatShortDateTime('2026-03-06T15:45:00Z', 'Not/AZone'), /Mar \d/);
});

test('bar CSV: local time column unchanged, blank for an unknown zone', () => {
  const bars = [{ date: '2026-03-06T15:45:00Z', open: 1, high: 2, low: 0.5, close: 1.5, volume: 10 }];
  assert.match(barsCsv(bars, 'TEST', '1D', 'America/New_York'), /"2026-03-06 10:45"/);
  assert.match(barsCsv(bars, 'TEST', '1D', 'Not/AZone'), /"2026-03-06T15:45:00Z","",1,/);
});

test('keyboard zoom steps through ranges and stops at the ends', () => {
  assert.equal(zoomRange(63, 'in'), 21);
  assert.equal(zoomRange(63, 'out'), 126);
  assert.equal(zoomRange(5, 'in'), 5);
  assert.equal(zoomRange(9999, 'out'), 9999);
  assert.equal(zoomRange('1D', 'out'), 5);
});
