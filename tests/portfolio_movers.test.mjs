import test from 'node:test';
import assert from 'node:assert/strict';
import { portfolioMovers, signedMoney, signedPoints } from '../src/portfolioMoversLogic.ts';

const held = (symbol, day_change, extra = {}) => ({ symbol, name: symbol + ' Inc', position: { quantity: 1 }, metrics: { value: 100, day_change, weight: 10 }, ...extra });

test('ranks held positions by dollars moved, ties by symbol', () => {
  const v = portfolioMovers([held('B', -50), held('A', 50), held('C', 10)], { value: 1000, day_change: 10, day_complete: true });
  assert.deepEqual(v.rows.map(r => r.symbol), ['A', 'B', 'C']);
  assert.equal(v.total, 10);
  assert.equal(v.totalPoints, 1.0101010101010102);
  assert.equal(v.unpriced, 0);
});

test('points are the move over the value before today, only when every holding is priced', () => {
  const full = portfolioMovers([held('A', 50)], { value: 1050, day_change: 50, day_complete: true });
  assert.equal(full.rows[0].points, 5);
  const partial = portfolioMovers([held('A', 50)], { value: 1050, day_change: 50, day_complete: false });
  assert.equal(partial.rows[0].points, null);
});

test('holdings without a day change are counted, not guessed; watched-only and sold names are ignored', () => {
  const v = portfolioMovers([held('A', null), held('B', 5), { symbol: 'W', name: 'W', position: null, metrics: null }, held('S', 9, { status: 'sold' }), held('N', NaN)], { value: 100, day_change: 5, day_complete: false });
  assert.deepEqual(v.rows.map(r => r.symbol), ['B']);
  assert.equal(v.unpriced, 2);
});

test('empty portfolio and formatting', () => {
  assert.deepEqual(portfolioMovers([], { value: null, day_change: null, day_complete: true }), { rows: [], total: 0, totalPoints: null, unpriced: 0 });
  assert.equal(signedMoney(-1234.5), '−$1,234.50');
  assert.equal(signedMoney(0), '$0.00');
  assert.equal(signedPoints(null), '—');
  assert.equal(signedPoints(0.126), '+0.13 pts');
});
