import test from 'node:test';
import assert from 'node:assert/strict';
import { sensitivityView } from '../src/portfolioSensitivityLogic.ts';

// Hand-built test rows, not market data.
const r = (symbol, beta, correlation, pairs = 120) => ({ symbol, name: symbol + ' Inc', pairs, beta, correlation, first_date: '2025-03-10', last_date: '2026-03-09' });

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', 5, {}, { rows: 'no' }]) assert.equal(sensitivityView(bad), null);
});
test('numbers read with two decimals and a real minus sign', () => {
  const v = sensitivityView({ as_of: '2026-03-09', note: 'n', rows: [r('AAA', 2, 1), r('BBB', -0.456, -0.3), r('ZER', -0.001, 0)] });
  assert.equal(v.asOf, '2026-03-09');
  assert.equal(v.reason, null);
  assert.deepEqual(v.rows.map(x => [x.symbol, x.beta, x.correlation, x.sessions]),
    [['AAA', '2.00', '1.00', '120'], ['BBB', '−0.46', '−0.30', '120'], ['ZER', '0.00', '0.00', '120']]);
});
test('too few shared sessions shows a dash and is flagged', () => {
  const [row] = sensitivityView({ rows: [r('FEW', null, null, 12)] }).rows;
  assert.deepEqual([row.beta, row.correlation, row.short], ['—', '—', true]);
});
test('reasons become plain text; malformed rows are dropped, never repaired', () => {
  assert.match(sensitivityView({ rows: [], reason: 'no_benchmark' }).reason, /SPY/);
  const v = sensitivityView({ rows: [null, r('', 1, 1), r('X', 'big', 1), r('Y', NaN, 1), r('OK', 1, 0.5)] });
  assert.deepEqual(v.rows.map(x => x.symbol), ['OK']);
});
test('a holding whose saved closes stop early says so; flat series explain the dash', () => {
  const v = sensitivityView({ as_of: '2026-12-04', rows: [
    { symbol: 'OLD', pairs: 130, beta: 1.2, correlation: 0.8, last_date: '2026-06-01' },
    { symbol: 'FLAT', pairs: 200, beta: 0, correlation: null, last_date: '2026-12-04' }] });
  assert.equal(v.rows[0].behind, 'saved closes end 2026-06-01');
  assert.deepEqual([v.rows[1].behind, v.rows[1].flat, v.rows[1].short], ['', true, false]);
});
