import test from 'node:test';
import assert from 'node:assert/strict';
import { costBasisRows, costBasisTotals, sortCostBasis } from '../src/costBasisLogic.ts';

const item = (symbol, quantity, avg_cost, value, unrealized = null, unrealized_pct = null) => ({
  symbol, position: quantity == null ? null : { quantity, avg_cost },
  metrics: value === undefined ? null : { value, unrealized, unrealized_pct },
});
const items = [
  item('AAA', 10, 5, 80, 30, 60),
  item('BBB', 2, 100, null),
  item('CCC', 4, 50, 160, -40, -20),
  item('DDD', null, 0, 10),
  item('EEE', 3, 10, undefined),
];

test('rows skip non-holdings and never invent a value for unpriced ones', () => {
  const rows = costBasisRows(items);
  assert.deepEqual(rows.map(r => r.symbol), ['AAA', 'BBB', 'CCC', 'EEE']);
  assert.equal(rows[0].cost, 50);
  assert.deepEqual([rows[1].cost, rows[1].value, rows[1].unrealized, rows[1].unrealized_pct], [200, null, null, null]);
  assert.deepEqual([rows[3].cost, rows[3].value], [30, null]);
});

test('totals cover priced holdings only', () => {
  const t = costBasisTotals(costBasisRows(items));
  assert.deepEqual(t, { cost: 250, value: 240, unrealized: -10, unrealized_pct: -4, priced: 2, holdings: 4 });
  assert.equal(costBasisTotals(costBasisRows([item('BBB', 2, 100, null)])), null);
  assert.equal(costBasisTotals([]), null);
});

test('sorting keeps unpriced holdings last in both directions', () => {
  const rows = costBasisRows(items);
  const order = (key, direction) => sortCostBasis(rows, { key, direction }).map(r => r.symbol);
  assert.deepEqual(order('cost', 'desc'), ['BBB', 'CCC', 'AAA', 'EEE']);
  assert.deepEqual(order('value', 'desc'), ['CCC', 'AAA', 'BBB', 'EEE']);
  assert.deepEqual(order('value', 'asc'), ['AAA', 'CCC', 'BBB', 'EEE']);
  assert.deepEqual(order('unrealized_pct', 'desc'), ['AAA', 'CCC', 'BBB', 'EEE']);
  assert.equal(sortCostBasis(rows, null).length, 4);
});
