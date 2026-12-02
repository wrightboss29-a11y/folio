import test from 'node:test';
import assert from 'node:assert/strict';
import { isFreshQuote } from '../src/marketBreadth.ts';

const now = Date.parse('2026-03-02T15:00:00Z');
const zone = 'America/New_York';

test('server verdict wins over the browser clock', () => {
  assert.equal(isFreshQuote({ timestamp: new Date(now - 3600_000).toISOString(), feed: 'iex', fresh: true }, zone, now), true);
  assert.equal(isFreshQuote({ timestamp: new Date(now - 60_000).toISOString(), feed: 'iex', fresh: false }, zone, now), false);
});

test('falls back to the browser clock when the service omits fresh', () => {
  assert.equal(isFreshQuote({ timestamp: new Date(now - 60_000).toISOString(), feed: 'iex' }, zone, now), true);
  assert.equal(isFreshQuote({ timestamp: new Date(now - 3600_000).toISOString(), feed: 'iex', fresh: null }, zone, now), false);
  assert.equal(isFreshQuote({ timestamp: null, fresh: null }, zone, now), false);
});
