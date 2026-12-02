import test from 'node:test';
import assert from 'node:assert/strict';
import { calculatePortfolioExposure } from '../src/portfolioExposureData.ts';

function holding(symbol, value, groups = [], quantity = 1) {
  return { symbol, groups, position: { quantity, avg_cost: 10 }, metrics: value == null ? null : { value } };
}

test('priced holding concentration and overlapping groups are calculated transparently', () => {
  const result = calculatePortfolioExposure([
    holding('AAA', 1000, ['AI', 'Compute']),
    holding('BBB', 500, ['AI']),
    holding('CCC', null, ['AI']),
  ]);
  assert.equal(result.totalPositions, 3);
  assert.equal(result.pricedPositions, 2);
  assert.equal(result.pricedValue, 1500);
  assert.equal(result.largest.symbol, 'AAA');
  assert.equal(result.largest.weight, 1000 / 1500 * 100);
  assert.ok(Math.abs(result.topThreeWeight - 100) < 1e-12);
  assert.ok(Math.abs(result.effectivePositions - 1.8) < 1e-12);
  assert.deepEqual(result.groups.map(group => [group.group, group.value, group.positions]), [['AI', 1500, 2], ['Compute', 1000, 1]]);
  assert.ok(Math.abs(result.groups.reduce((sum, group) => sum + group.weight, 0) - (1000 / 1500 * 100 + 100)) < 1e-12);
});

test('no holdings or no positive priced values produce unavailable concentration metrics', () => {
  const empty = calculatePortfolioExposure([]);
  assert.equal(empty.totalPositions, 0);
  assert.equal(empty.largest, null);
  assert.equal(empty.topThreeWeight, null);
  const unpriced = calculatePortfolioExposure([holding('AAA', null)]);
  assert.equal(unpriced.totalPositions, 1);
  assert.equal(unpriced.pricedPositions, 0);
  assert.equal(unpriced.effectivePositions, null);
});
