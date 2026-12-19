import test from 'node:test';
import assert from 'node:assert/strict';
import { newestSession, stalePriceLabel, priceFreshnessNote } from '../src/priceFreshnessLogic.ts';

const NY = 'America/New_York';
const live = (timestamp, value = 100) => ({ metrics: { value }, market_quote: { timestamp }, quote: null });
const daily = (date, value = 100) => ({ metrics: { value }, market_quote: null, quote: { date } });

test('flags only rows older than the newest session, formatted in New York time', () => {
  const rows = [live('2026-12-03T15:30:00Z'), daily('2026-11-20'), daily('2026-12-03'), live('2026-12-04T03:00:00Z')];
  // 03:00Z on Dec 4 is still the evening of Dec 3 in New York
  assert.equal(newestSession(rows, NY), '2026-12-03');
  assert.deepEqual(rows.map(r => stalePriceLabel(r, '2026-12-03', NY)), [null, 'price from Nov 20', null, null]);
  assert.ok(priceFreshnessNote.includes('earlier sessions'));
});

test('adds the year only when the saved price is more than 300 days older than the newest session', () => {
  assert.equal(stalePriceLabel(daily('2025-11-20'), '2026-12-03', NY), 'price from Nov 20, 2025');
  assert.equal(stalePriceLabel(daily('2026-02-06'), '2026-12-03', NY), 'price from Feb 6'); // 300 days: short form
  assert.equal(stalePriceLabel(daily('2026-02-05'), '2026-12-03', NY), 'price from Feb 5, 2026'); // 301 days
});

test('unpriced or undated rows are never flagged and do not set the newest session', () => {
  const unpriced = { metrics: { value: null }, market_quote: null, quote: { date: '2026-12-10' } };
  const undated = { metrics: { value: 5 }, market_quote: null, quote: null };
  assert.equal(newestSession([unpriced, undated], NY), null);
  assert.equal(stalePriceLabel(unpriced, '2026-12-03', NY), null);
  assert.equal(stalePriceLabel(undated, '2026-12-03', NY), null);
  assert.equal(newestSession([unpriced, daily('2026-12-01')], NY), '2026-12-01');
});
