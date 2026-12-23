import test from 'node:test';
import assert from 'node:assert/strict';
import { computeMarketStatus, regularHours, compactAge } from '../src/marketStatus.ts';

// Test-only quote stand-ins, not market data.
const NOW = Date.parse('2026-12-02T16:30:00Z');
const q = (timestamp, feed = 'iex', fresh = undefined) => ({ timestamp, feed, fresh });

test('live when a selected-feed quote is inside its freshness window', () => {
  const s = computeMarketStatus([q('2026-12-02T16:25:00Z'), q('2026-12-02T12:00:00Z')], 'iex', 'America/New_York', NOW);
  assert.equal(s.kind, 'live'); assert.equal(s.fresh, 1); assert.equal(s.total, 2);
  assert.equal(s.latestAt, Date.parse('2026-12-02T16:25:00Z'));
});

test('stale when quotes exist but none are fresh, and the age is kept', () => {
  const s = computeMarketStatus([q('2026-12-02T12:30:00Z')], 'iex', 'America/New_York', NOW);
  assert.equal(s.kind, 'stale'); assert.equal(s.fresh, 0);
  assert.equal(compactAge(s.latestAt, NOW), '4 h');
});

test('a fresh quote from another feed does not make the selected feed live', () => {
  const s = computeMarketStatus([q('2026-12-02T16:29:00Z', 'delayed_sip')], 'iex', 'America/New_York', NOW);
  assert.equal(s.kind, 'stale'); assert.equal(s.otherFeed, 1);
});

test('none when nothing has a usable timestamp; nothing is invented', () => {
  const s = computeMarketStatus([q(null), q('not a date')], 'iex', 'America/New_York', NOW);
  assert.deepEqual(s, { kind: 'none', latestAt: null, fresh: 0, total: 0, otherFeed: 0 });
  assert.equal(compactAge(null, NOW), null);
});

test('the service verdict (fresh flag) wins over the browser clock', () => {
  const s = computeMarketStatus([q('2026-12-02T16:29:00Z', 'iex', false)], 'iex', 'America/New_York', NOW);
  assert.equal(s.kind, 'stale');
});

test('regular hours use New York time on weekdays only', () => {
  assert.equal(regularHours(Date.parse('2026-12-02T15:00:00Z')), 'regular'); // Wed 10:00 ET
  assert.equal(regularHours(Date.parse('2026-12-02T14:29:00Z')), 'outside'); // 09:29 ET
  assert.equal(regularHours(Date.parse('2026-12-02T21:00:00Z')), 'outside'); // 16:00 ET
  assert.equal(regularHours(Date.parse('2026-12-05T16:00:00Z')), 'outside'); // Saturday
});

test('compactAge words', () => {
  assert.equal(compactAge(NOW - 10_000, NOW), 'under a minute');
  assert.equal(compactAge(NOW - 5 * 60_000, NOW), '5 min');
  assert.equal(compactAge(NOW - 72 * 3600_000, NOW), '3 days');
  assert.equal(compactAge(NOW + 10 * 60_000, NOW), null);
});
