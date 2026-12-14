import test from 'node:test';
import assert from 'node:assert/strict';
import { cashView, daysHeld, holdingChanges, holdingRows, holdingsCsv, isB5Portfolio, monthLeaders, readSnapshot, snapshotOf } from '../src/b5-portfolio-logic.ts';

// TEST data only, not market prices.
const h = (symbol, over = {}) => ({ symbol, quantity: 2, avg_cost: 10, cost: 20, last_close: 12, last_date: '2026-12-01', value: 24, unrealized: 4, realized: 0, fees: 0, buys: 0, sells: 0,
  first_held_at: null, first_held_source: null, month_start_date: null, month_change: null, weight_now: null, weight_then: null, ...over });
const data = (holdings, over = {}) => ({ holdings, drift: { days: 30, from: null, to: null }, cash: null, note: '',
  totals: { realized: 0, fees: 0, unrealized: 4, value: 24, priced: 1, held: 1, oldest_close: '2026-11-27', newest_close: '2026-12-01' }, ...over });
const NOW = Date.parse('2026-12-10T12:00:00Z');

test('shape check hides the hub for an older service', () => {
  assert.equal(isB5Portfolio(null), false);
  assert.equal(isB5Portfolio({ holdings: [] }), false);
  assert.equal(isB5Portfolio(data([])), true);
});
test('days held counts whole days and refuses unknown or future dates', () => {
  assert.equal(daysHeld('2026-12-01T12:00:00Z', NOW), 9);
  assert.equal(daysHeld(null, NOW), null);
  assert.equal(daysHeld('2027-01-01T00:00:00Z', NOW), null);
});
test('rows show dashes for missing data and flag a stale close', () => {
  const [a, b, c] = holdingRows(data([
    h('AAA', { first_held_at: '2026-12-09T12:00:00Z', first_held_source: 'ledger', realized: 3.5, fees: 1.25, buys: 2, sells: 1, month_change: -1, weight_then: 40, weight_now: 45.04 }),
    h('BBB', { last_date: '2026-11-27', first_held_at: '2026-11-01T00:00:00Z', first_held_source: 'change_log' }),
    h('CCC', { quantity: null, avg_cost: null, value: null, unrealized: null, last_date: null, realized: -2 }),
  ]), NOW);
  assert.deepEqual([a.realized, a.fees, a.trades, a.since, a.month, a.drift, a.stale], ['+$3.50', '$1.25', '2 buys · 1 sell', '2026-12-09 · 1 day', '−$1.00', '40.0% → 45.0% (+5.0 pts)', false]);
  assert.equal(b.since, '2026-11-01 · 39 days (entered by hand)');
  assert.equal(b.stale, true);
  assert.deepEqual([b.fees, b.trades, b.month, b.drift], ['—', '—', '—', '—']);
  assert.deepEqual([c.held, c.unrealized, c.realized, c.asOf], [false, 'closed', '−$2.00', '—']);
});
test('month leaders need a month change and name the smallest only when there are two', () => {
  assert.equal(monthLeaders(data([h('A')])), null);
  assert.equal(monthLeaders(data([h('A', { month_change: 5 })])).worst, null);
  const m = monthLeaders(data([h('A', { month_change: 5 }), h('B', { month_change: -3 }), h('C', { month_change: 1 })]));
  assert.deepEqual([m.best.symbol, m.worst.symbol], ['A', 'B']);
});
test('cash share needs a priced total and non-negative cash', () => {
  assert.equal(cashView(data([])), null);
  assert.deepEqual(cashView(data([], { cash: { balance: 8, as_of: '2026-12-01T00:00:00Z' } })), { balance: '$8.00', share: '25.0%', negative: false, asOf: '2026-12-01' });
  const neg = cashView(data([], { cash: { balance: -5, as_of: '' } }));
  assert.deepEqual([neg.share, neg.negative], ['—', true]);
  assert.equal(cashView(data([], { cash: { balance: 5, as_of: '' }, totals: { ...data([]).totals, value: null } })).share, '—');
});
test('holding changes between snapshots', () => {
  const before = { at: 1, holdings: { A: [1, 10], B: [2, 5], C: [3, 1] } };
  const after = snapshotOf(data([h('A', { quantity: 1, avg_cost: 10.001 }), h('B', { quantity: 0.1 + 0.2, avg_cost: 6 }), h('D', { quantity: 4 }), h('E', { quantity: 0 })]), 2);
  assert.deepEqual(holdingChanges(before, after), ['B: 2 → 0.3 shares', 'B: average cost $5.00 → $6.00', 'C: no longer held (was 3 shares)', 'D: added, 4 shares']);
  assert.equal(readSnapshot('nope'), null);
  assert.equal(readSnapshot(JSON.stringify(after)).at, 2);
});
test('CSV keeps empty cells for missing data and neutralises formulas', () => {
  const csv = holdingsCsv(data([h('=X', { value: null })]));
  assert.match(csv.split('\r\n')[1], /^"'=X",2,10,20,12,"2026-12-01","",/);
  assert.match(holdingsCsv(data([h('LOSS', { unrealized: -4 })])).split('\r\n')[1], /,-4,/);  // a loss stays a number, not "'-4" text
});
