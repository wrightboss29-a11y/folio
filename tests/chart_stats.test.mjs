import test from 'node:test';
import assert from 'node:assert/strict';
import { latestSession, previousCloseFor, computeKeyStats, barsCsv } from '../src/chartStats.ts';

// Test-only stand-ins for saved bars and quotes; they are not market data.
const TZ = 'America/New_York';
const minute = (time, o, h, l, c, v) => ({ date: time, open: o, high: h, low: l, close: c, volume: v, source: 'fixture', updated_at: time });
const day = (date, o, h, l, c, v) => ({ date, open: o, high: h, low: l, close: c, volume: v, source: 'fixture', updated_at: date });
const quote = (extra = {}) => ({ close: 11, previous_close: 10, open: 10.1, high: 11.2, low: 10, volume: 5000, timestamp: '2026-12-02T15:00:00Z', feed: 'iex', updated_at: '2026-12-02T15:00:01Z', ...extra });
const session1 = [minute('2026-12-01T15:00:00Z', 9, 9.5, 8.9, 9.2, 100), minute('2026-12-01T15:01:00Z', 9.2, 9.6, 9.1, 9.4, 100)];
const session2 = [minute('2026-12-02T14:30:00Z', 10.1, 10.4, 10.0, 10.3, 200), minute('2026-12-02T14:31:00Z', 10.3, 10.9, 10.2, 10.8, 300)];
const dailyBars = [day('2026-11-30', 8, 9, 8, 8.8, 1000), day('2026-12-01', 8.9, 9.8, 8.8, 9.4, 2000)];

test('1D keeps only the newest saved session', () => {
  const result = latestSession([...session2, ...session1], TZ);
  assert.equal(result.day, '2026-12-02');
  assert.equal(result.bars.length, 2);
  assert.deepEqual(latestSession([], TZ), { day: null, bars: [] });
});

test('previous close prefers the saved snapshot for that day, then the last earlier daily close, else nothing', () => {
  assert.deepEqual(previousCloseFor('2026-12-02', dailyBars, quote(), TZ), { value: 10, source: 'snapshot', asOf: null });
  assert.deepEqual(previousCloseFor('2026-12-02', dailyBars, null, TZ), { value: 9.4, source: 'daily-bar', asOf: '2026-12-01' });
  assert.deepEqual(previousCloseFor('2026-12-02', [], null, TZ), { value: null, source: null, asOf: null });
  // A snapshot from another day says nothing about this day's previous close.
  assert.equal(previousCloseFor('2026-12-02', dailyBars, quote({ timestamp: '2026-12-01T15:00:00Z' }), TZ).value, 9.4);
  assert.equal(previousCloseFor(null, dailyBars, quote(), TZ).value, null);
});

test('intraday stats come from the saved snapshot when it is for the same session', () => {
  const stats = computeKeyStats('intraday', session2, dailyBars, quote(), TZ);
  assert.equal(stats.price.value, 11);
  assert.equal(stats.price.source, 'snapshot');
  assert.equal(stats.previousClose.value, 10);
  assert.ok(Math.abs(stats.change - 1) < 1e-9);
  assert.ok(Math.abs(stats.changePct - 10) < 1e-9);
  assert.deepEqual([stats.open.value, stats.high.value, stats.low.value, stats.volume.value], [10.1, 11.2, 10, 5000]);
  assert.equal(stats.feed, 'iex');
});

test('without a snapshot the stats come from the saved minute bars and say so', () => {
  const stats = computeKeyStats('intraday', session2, dailyBars, null, TZ);
  assert.equal(stats.price.value, 10.8);
  assert.equal(stats.price.source, 'minute-bars');
  assert.equal(stats.previousClose.value, 9.4);
  assert.equal(stats.previousClose.source, 'daily-bar');
  assert.equal(stats.open.value, 10.1);
  assert.equal(stats.high.value, 10.9);
  assert.equal(stats.low.value, 10.0);
  assert.equal(stats.volume.value, 500);
  assert.equal(stats.volume.source, 'minute-bars');
});

test('a missing field stays missing: no high or low from closes, no previous close from thin air', () => {
  const bare = [{ date: '2026-12-02T14:30:00Z', close: 10, volume: Number.NaN, source: 'x', updated_at: '' }, { date: '2026-12-02T14:31:00Z', close: 11, volume: 5, source: 'x', updated_at: '' }];
  const stats = computeKeyStats('intraday', bare, [], null, TZ);
  assert.equal(stats.open.value, null);
  assert.equal(stats.high.value, null);
  assert.equal(stats.low.value, null);
  assert.equal(stats.volume.value, null);
  assert.equal(stats.previousClose.value, null);
  assert.equal(stats.change, null);
  assert.equal(stats.changePct, null);
});

test('with no minute bars the snapshot still supplies honest key stats for its own session', () => {
  const stats = computeKeyStats('intraday', [], dailyBars, quote(), TZ);
  assert.equal(stats.day, '2026-12-02');
  assert.equal(stats.price.value, 11);
  assert.equal(stats.volume.value, 5000);
  const nothing = computeKeyStats('intraday', [], [], null, TZ);
  assert.equal(nothing.price.value, null);
  assert.equal(nothing.day, null);
});

test('a snapshot older than the last saved minute bar does not override that bar', () => {
  const stats = computeKeyStats('intraday', session2, dailyBars, quote({ timestamp: '2026-12-02T14:30:30Z' }), TZ);
  assert.equal(stats.price.source, 'minute-bars');
  assert.equal(stats.price.value, 10.8);
});

test('daily stats use the latest shown bar and the bar before it', () => {
  const stats = computeKeyStats('daily', dailyBars, dailyBars, quote(), TZ);
  assert.equal(stats.price.value, 9.4);
  assert.equal(stats.previousClose.value, 8.8);
  assert.equal(stats.previousClose.asOf, '2026-11-30');
  assert.ok(Math.abs(stats.changePct - (9.4 / 8.8 - 1) * 100) < 1e-9);
  assert.deepEqual([stats.open.value, stats.high.value, stats.low.value, stats.volume.value], [8.9, 9.8, 8.8, 2000]);
  const single = computeKeyStats('daily', [dailyBars[0]], [dailyBars[0]], null, TZ);
  assert.equal(single.previousClose.value, null);
  assert.equal(single.change, null);
});

test('csv exports exactly the bars given, blank where a field was not saved', () => {
  const csv = barsCsv([session2[0], { date: '2026-12-02T14:32:00Z', close: 11, volume: 1, source: '=evil', updated_at: '' }], 'ABC', '1D', TZ);
  const lines = csv.trim().split('\r\n');
  assert.equal(lines.length, 3);
  assert.equal(lines[1], '"ABC","1D","2026-12-02T14:30:00Z","2026-12-02 09:30",10.1,10.4,10,10.3,200,"fixture"');
  assert.equal(lines[2], '"ABC","1D","2026-12-02T14:32:00Z","2026-12-02 09:32","","","",11,1,"\'=evil"');
});
