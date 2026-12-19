import test from 'node:test';
import assert from 'node:assert/strict';
import { rankMostActive, formatVolume } from '../src/mostActive.ts';

// Test-only stand-ins for saved API fields; not market data.
const NOW = Date.parse('2026-12-02T16:30:00Z');
const base = { groups: [], status: 'watching', verified: true, cik: null, position: null, metrics: null };
const snap = (symbol, volume, pct = 1, timestamp = '2026-12-02T16:25:00Z') => ({ ...base, symbol, name: symbol, quote: null, indicators: { daily_pct: pct },
  market_quote: { close: 10, previous_close: 9, open: null, high: null, low: null, volume, timestamp, feed: 'iex', updated_at: timestamp } });
const daily = (symbol, date, volume) => ({ ...base, symbol, name: symbol, market_quote: null, quote: { date, close: 5, volume, source: 'd', updated_at: date },
  daily_quote: { date, close: 5, volume, source: 'd', updated_at: date }, daily_indicators: { daily_pct: -1 }, indicators: { daily_pct: -1 } });

test('ranks by saved volume, newest session only, and counts what it could not rank', () => {
  const result = rankMostActive([snap('AAA', 500), snap('BBB', 900), snap('CCC', 0), daily('DDD', '2026-12-01', 99999), { ...base, symbol: 'EEE', name: 'E', quote: null, market_quote: null, indicators: {} }], 'America/New_York', NOW, 8, 'iex');
  assert.equal(result.session, '2026-12-02');
  assert.deepEqual(result.rows.map(row => row.symbol), ['BBB', 'AAA']);
  assert.equal(result.eligible, 5);
  assert.equal(result.earlierSession, 1);
  assert.equal(result.withoutVolume, 2);
  assert.equal(result.rows[0].fresh, true);
});

test('the limit applies after ranking and ties are stable', () => {
  const rows = rankMostActive([snap('B', 10), snap('A', 10), snap('C', 20)], 'America/New_York', NOW, 2).rows;
  assert.deepEqual(rows.map(row => row.symbol), ['C', 'A']);
});

test('unconfirmed or inactive names are never ranked, and nothing is invented when empty', () => {
  const result = rankMostActive([{ ...snap('AAA', 5), verified: false }, { ...snap('BBB', 5), status: 'sold' }], 'America/New_York', NOW);
  assert.deepEqual(result.rows, []);
  assert.equal(result.session, null);
  assert.equal(result.eligible, 0);
});

test('daily-close volume is used only when no snapshot volume exists and is labelled so', () => {
  const [row] = rankMostActive([daily('DDD', '2026-12-02', 1234)], 'America/New_York', NOW).rows;
  assert.equal(row.basis, 'daily-close');
  assert.equal(row.fresh, null);
  assert.equal(row.changePct, -1);
});

test('volume labels', () => {
  assert.equal(formatVolume(1_500_000), '1.50M');
  assert.equal(formatVolume(2_500), '2.5K');
  assert.equal(formatVolume(12), '12');
  assert.equal(formatVolume(3e9), '3.00B');
});

test('one-exchange snapshot volume and consolidated daily volume are never ranked against each other', () => {
  // Test-only numbers: the daily bar is far larger than the snapshot, as consolidated volume would be.
  const result = rankMostActive([daily('BIG', '2026-12-02', 30_000_000), snap('AAA', 400_000), snap('OLD', 900_000, 1, '2026-12-02T09:00:00Z')], 'America/New_York', NOW);
  assert.deepEqual(result.rows.map(row => [row.symbol, row.basis, row.fresh]), [['AAA', 'snapshot', true], ['OLD', 'snapshot', false], ['BIG', 'daily-close', null]]);
});
