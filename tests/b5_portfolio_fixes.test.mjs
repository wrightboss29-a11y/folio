import test from 'node:test';
import assert from 'node:assert/strict';
import { costBasisRows, costBasisTotals, priceDatesNote } from '../src/costBasisLogic.ts';
import { formatUsd, moneyDirection, sumMoney } from '../src/portfolioMoney.ts';
import { holdingMarkdown } from '../src/holdingMarkdownLogic.ts';
import { thresholdText } from '../src/alertsHealthLogic.ts';
import { unreadByFilter } from '../src/alertTools.ts';
import { concentrationWarnings } from '../src/concentrationLogic.ts';

// TEST data only.
const item = (symbol, quantity, avg_cost, value, extra = {}) => ({ symbol, position: { quantity, avg_cost }, metrics: value == null ? null : { value, unrealized: value - quantity * avg_cost, unrealized_pct: null }, ...extra });

test('cost basis totals are exact to the cent', () => {
  const t = costBasisTotals(costBasisRows([item('A', 1, 0.1, 0.1), item('B', 1, 0.2, 0.2)]));
  assert.equal(t.cost, 0.3);
  assert.equal(t.unrealized, 0);
  assert.equal(sumMoney([0.1, 0.2]), 0.3);
});
test('money never reads -$0.00 and a sub-cent residue has no direction', () => {
  assert.equal(formatUsd(-0.001), '$0.00');
  assert.equal(formatUsd(null), '—');
  assert.equal(moneyDirection(-0.004), undefined);
  assert.equal(moneyDirection(-0.01), false);
  assert.equal(moneyDirection(2), true);
});
test('cost basis says which dates its prices are from', () => {
  const rows = costBasisRows([item('A', 1, 1, 2, { quote: { date: '2026-12-01' } }), item('B', 1, 1, 2, { market_quote: { timestamp: '2026-12-03T15:00:00Z' } }), item('C', 1, 1, null)]);
  assert.equal(rows[2].asOf, null);
  assert.equal(priceDatesNote(rows), 'Prices from 2026-12-01 to 2026-12-03, so totals mix sessions.');
  assert.equal(priceDatesNote(rows.slice(0, 1)), 'Prices as of 2026-12-01.');
  assert.equal(priceDatesNote([]), '');
});
test('holding summary shows shares without float noise', () => {
  const md = holdingMarkdown({ symbol: 'A', name: 'A TEST', groups: [], position: { quantity: 0.1 + 0.2, avg_cost: 1 }, metrics: null, quote: null, market_quote: null }, '2026-12-01');
  assert.match(md, /\| Shares \| 0\.3 \|/);
});
test('price thresholds show cents when they have them', () => {
  assert.equal(thresholdText('price_above', 1.5), '$1.50');
  assert.equal(thresholdText('price_below', 100), '$100');
  assert.equal(thresholdText('daily_move', 1.1000000000000001), '1.1%');
});
test('unread counts leave out alerts that are snoozed until later', () => {
  const now = Date.parse('2026-12-02T12:00:00Z');
  const a = (id, snoozed_until = null) => ({ id, symbol: 'A', kind: 'daily_move', title: 't', body: '', url: '', created_at: '2026-12-01T00:00:00Z', read_at: null, snoozed_until });
  const counts = unreadByFilter([a('1'), a('2', '2026-12-03T00:00:00Z'), a('3', '2026-12-01T00:00:00Z')], now);
  assert.equal(counts.all, 2);
});
test('concentration check skips holdings without a weight', () => {
  assert.deepEqual(concentrationWarnings(10, [{ name: 'A', weight: null }, { name: 'B', weight: 20 }], []).positions.length, 1);
});
