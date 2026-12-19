import test from 'node:test';
import assert from 'node:assert/strict';
import { buildSectorRows } from '../src/sectorBreakdown.ts';
import { overlaySectorBenchmarks } from '../src/sectorBenchmarkRows.ts';

const now = Date.parse('2026-03-02T15:00:00Z');
const zone = 'America/New_York';
const stamp = new Date(now - 60_000).toISOString();
const bench = (symbol, close, previous_close, extra = {}) => ({ symbol, name: symbol, close, previous_close, change_pct: null, timestamp: stamp, feed: 'iex', updated_at: stamp, fresh: true, age_seconds: 60, ...extra });

test('benchmark prices fill funds that are not tracked', () => {
  const base = buildSectorRows([], zone, now, 'iex');
  const rows = overlaySectorBenchmarks(base, [bench('XLK', 110, 100)], zone, now, 'iex');
  const xlk = rows.find(row => row.symbol === 'XLK');
  assert.equal(xlk.state, 'priced');
  assert.ok(Math.abs(xlk.changePct - 10) < 1e-9);
  assert.equal(xlk.fresh, true);
  assert.equal(rows.find(row => row.symbol === 'XLF').state, 'not-tracked');
});

test('missing or unusable benchmark data is never zero-filled', () => {
  const base = buildSectorRows([], zone, now, 'iex');
  const rows = overlaySectorBenchmarks(base, [bench('XLK', null, 100), bench('XLF', 50, 0), bench('XLE', 50, 40, { timestamp: null })], zone, now, 'iex');
  for (const symbol of ['XLK', 'XLF', 'XLE']) assert.equal(rows.find(row => row.symbol === symbol).changePct, null);
  assert.equal(overlaySectorBenchmarks(base, undefined, zone, now), base);
});

test('server fresh=false marks the row older and a wrong feed is not fresh', () => {
  const base = buildSectorRows([], zone, now, 'iex');
  const rows = overlaySectorBenchmarks(base, [bench('XLK', 101, 100, { fresh: false }), bench('XLV', 101, 100, { feed: 'sip', fresh: true })], zone, now, 'iex');
  assert.equal(rows.find(row => row.symbol === 'XLK').fresh, false);
  assert.equal(rows.find(row => row.symbol === 'XLV').fresh, false);
});
