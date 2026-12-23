import test from 'node:test';
import assert from 'node:assert/strict';
import { gapsView } from '../src/priceGapsLogic.ts';

// Hand-built test data, not prices.
const r = (symbol, gap_pct, close_pct = 1) => ({ symbol, name: symbol + ' Inc', gap_pct, close_pct, prev_date: '2026-03-09', prev_close: 100, date: '2026-03-10', open: 100 * (1 + gap_pct / 100), close: 101 });

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', 5, {}, { rows: 'no' }]) assert.equal(gapsView(bad), null);
});
test('rows keep server order and read plainly with signed percents', () => {
  const v = gapsView({ as_of: '2026-03-10', rows: [r('DN', -10, 2.5), r('UP', 5, -4), r('FLAT', 0.02, 0)] });
  assert.equal(v.asOf, '2026-03-10');
  assert.deepEqual(v.rows.map(x => [x.symbol, x.gap, x.openToClose]), [['DN', '−10.0%', '+2.5%'], ['UP', '+5.0%', '−4.0%'], ['FLAT', '0.0%', '0.0%']]);
  assert.equal(v.rows[0].span, '100.00 on 2026‑03‑09 → open 90.00 on 2026‑03‑10'); // non-breaking hyphens
});
test('malformed rows are dropped, never repaired', () => {
  const v = gapsView({ as_of: 'soon', rows: [null, r('', -5), { ...r('X', -5), prev_date: 'Mar 9' }, { ...r('Y', NaN) }, { ...r('Z', 3), open: null }, r('OK', -5)] });
  assert.equal(v.asOf, null);
  assert.deepEqual(v.rows.map(x => x.symbol), ['OK']);
});
