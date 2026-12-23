import test from 'node:test';
import assert from 'node:assert/strict';
import { rangesView } from '../src/priceRangesLogic.ts';

// Hand-built test data, not prices.
const r = (symbol, ratio) => ({ symbol, name: symbol + ' Inc', date: '2026-03-10', range_pct: 2 * ratio, avg_range_pct: 2, ratio, sessions: 20, high: 100 + ratio, low: 100 - ratio, close: 100 });

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', 5, {}, { rows: 'no' }]) assert.equal(rangesView(bad), null);
});
test('rows keep server order and read as percents and multiples', () => {
  const v = rangesView({ as_of: '2026-03-10', rows: [r('WIDE', 2.4), r('MID', 1.25)] });
  assert.equal(v.asOf, '2026-03-10');
  assert.deepEqual(v.rows.map(x => [x.symbol, x.range, x.avg, x.ratio]), [['WIDE', '4.8%', '2.0%', '2.4×'], ['MID', '2.5%', '2.0%', '1.3×']]);
  assert.equal(v.rows[0].detail, '2026‑03‑10 · high 102.40 low 97.60 · average of 20 sessions'); // non-breaking hyphens
});
test('malformed rows are dropped, never repaired', () => {
  const v = rangesView({ as_of: 'soon', rows: [null, r('', 2), { ...r('X', 2), date: 'Mar 10' }, { ...r('Y', NaN) }, { ...r('Z', 3), high: null }, r('OK', 2)] });
  assert.equal(v.asOf, null);
  assert.deepEqual(v.rows.map(x => x.symbol), ['OK']);
});
