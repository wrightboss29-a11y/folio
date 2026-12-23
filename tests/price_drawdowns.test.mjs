import test from 'node:test';
import assert from 'node:assert/strict';
import { drawdownsView } from '../src/priceDrawdownsLogic.ts';

const r = (symbol, max_pct, from_high_pct = -3) => ({ symbol, name: symbol + ' Inc', max_pct, peak_date: '2026-01-05', peak_close: 200, trough_date: '2026-02-09', trough_close: 100, from_high_pct, bars: 120 });

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', 5, {}, { rows: 'no' }]) assert.equal(drawdownsView(bad), null);
});
test('rows keep server order and read plainly', () => {
  const v = drawdownsView({ as_of: '2026-03-09', rows: [r('AAA', -50, -40), r('BBB', 0, 0)] });
  assert.equal(v.asOf, '2026-03-09');
  assert.deepEqual(v.rows.map(x => [x.symbol, x.fall, x.fromHigh]), [['AAA', '−50.0%', '−40.0%'], ['BBB', '0.0%', '0.0%']]);
  assert.equal(v.rows[0].span, '200.00 on 2026-01-05 to 100.00 on 2026-02-09');
  assert.equal(v.rows[1].span, 'no fall in the saved closes');
});
test('malformed rows are dropped, never repaired', () => {
  const v = drawdownsView({ as_of: 'soon', rows: [null, r('', -5), { ...r('X', -5), peak_date: 'Jan 5' }, { ...r('Y', NaN) }, r('OK', -5)] });
  assert.equal(v.asOf, null);
  assert.deepEqual(v.rows.map(x => x.symbol), ['OK']);
});
