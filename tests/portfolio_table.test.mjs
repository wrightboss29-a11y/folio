import test from 'node:test';
import assert from 'node:assert/strict';
import { sortHoldings, filterHoldings, nextSort, signedMoney, coverageLabel, todayLabel } from '../src/portfolioTable.ts';

const row = (symbol, value, day_change = null) => ({ symbol, position: { quantity: 1, avg_cost: 1 }, metrics: value == null ? null : { value, unrealized: null, unrealized_pct: null, day_change, weight: null } });
const rows = [row('AAA', 100, -5), row('BBB', null), row('CCC', 300, 2), row('DDD', 200)];

test('sort puts unpriced holdings last in both directions', () => {
  assert.deepEqual(sortHoldings(rows, { key: 'value', dir: 'desc' }).map(r => r.symbol), ['CCC', 'DDD', 'AAA', 'BBB']);
  assert.deepEqual(sortHoldings(rows, { key: 'value', dir: 'asc' }).map(r => r.symbol), ['AAA', 'DDD', 'CCC', 'BBB']);
  assert.deepEqual(sortHoldings(rows, { key: 'day_change', dir: 'desc' }).map(r => r.symbol), ['CCC', 'AAA', 'BBB', 'DDD']);
  assert.equal(sortHoldings(rows, null), rows);
  assert.deepEqual(sortHoldings(rows, { key: 'symbol', dir: 'desc' }).map(r => r.symbol), ['DDD', 'CCC', 'BBB', 'AAA']);
});

test('filter splits priced from unpriced', () => {
  assert.deepEqual(filterHoldings(rows, 'priced').map(r => r.symbol), ['AAA', 'CCC', 'DDD']);
  assert.deepEqual(filterHoldings(rows, 'unpriced').map(r => r.symbol), ['BBB']);
  assert.equal(filterHoldings(rows, 'all'), rows);
});

test('header clicks cycle large-first, small-first, default', () => {
  const a = nextSort(null, 'value');
  assert.deepEqual(a, { key: 'value', dir: 'desc' });
  const b = nextSort(a, 'value');
  assert.deepEqual(b, { key: 'value', dir: 'asc' });
  assert.equal(nextSort(b, 'value'), null);
  assert.deepEqual(nextSort(null, 'symbol'), { key: 'symbol', dir: 'asc' });
});

test('labels never guess missing data', () => {
  assert.equal(signedMoney(null), '—');
  assert.equal(signedMoney(12.5), '+$12.50');
  assert.equal(signedMoney(-3), '−$3.00');
  assert.equal(signedMoney(-0.004), '$0.00');
  assert.equal(signedMoney(0.004), '$0.00');
  assert.equal(signedMoney(-0.005), '−$0.01');
  assert.equal(coverageLabel({ priced: 0, positions: 0, complete: false }), '');
  assert.equal(coverageLabel({ priced: 2, positions: 3, complete: false }), '2 of 3 holdings priced · totals leave out unpriced holdings');
  assert.equal(coverageLabel({ priced: 1, positions: 1, complete: true }), '1 of 1 holding priced');
  const mixed = { priced: 2, positions: 2, complete: true, oldest_price_at: '2026-11-21', newest_price_at: '2026-12-03' };
  assert.equal(coverageLabel(mixed), '2 of 2 holdings priced · oldest price is from 2026-11-21, so totals mix sessions');
  assert.equal(coverageLabel({ ...mixed, oldest_price_at: '2026-12-02' }), '2 of 2 holdings priced'); // one session apart is normal
  assert.equal(todayLabel({ day_change: null, day_complete: false, positions: 2 }).value, '—');
  assert.match(todayLabel({ day_change: 4, day_complete: false, positions: 2 }).note, /Partial/);
  assert.equal(todayLabel({ day_change: 4, day_complete: true, positions: 2 }).value, '+$4.00');
});

test('coverage label says how many holdings are priced from quotes that are no longer current', () => {
  const base = { priced: 3, positions: 3, complete: true };
  assert.ok(!/no longer current/.test(coverageLabel(base)));
  assert.ok(!/no longer current/.test(coverageLabel({ ...base, stale_priced: 0 })));
  assert.match(coverageLabel({ ...base, stale_priced: 2 }), /2 priced from a quote that is no longer current/);
});

test('technical sort: orders by the indicator and keeps missing readings last in both directions', () => {
  const rows = [{ symbol: 'AAA', indicators: { adx14: 20 } }, { symbol: 'BBB', indicators: { adx14: null } }, { symbol: 'CCC', indicators: { adx14: 40 } }, { symbol: 'DDD' }];
  const names = sort => sortHoldings(rows, sort).map(r => r.symbol);
  assert.deepEqual(names({ key: 'adx14', dir: 'desc' }), ['CCC', 'AAA', 'BBB', 'DDD']);
  assert.deepEqual(names({ key: 'adx14', dir: 'asc' }), ['AAA', 'CCC', 'BBB', 'DDD']);
  assert.deepEqual(nextSort(null, 'adx14'), { key: 'adx14', dir: 'desc' });
});
