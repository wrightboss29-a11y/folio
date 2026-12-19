import test from 'node:test';
import assert from 'node:assert/strict';
import { bigMovesView } from '../src/priceBigMovesLogic.ts';

// Hand-built test data, not prices.
const m = (symbol, pct, date = '2026-02-10') => ({ symbol, name: symbol + ' Inc', date, prev_date: '2026-02-09', prev_close: 100, close: 100 + pct, pct });

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', 5, {}, { up: [] }, { up: 'no', down: [] }]) assert.equal(bigMovesView(bad), null);
});
test('rows keep server order and read plainly', () => {
  const v = bigMovesView({ as_of: '2026-03-09', up: [m('AAA', 12.34), m('AAA', 3, '2026-02-11')], down: [m('BBB', -20)] });
  assert.equal(v.asOf, '2026-03-09');
  assert.deepEqual(v.up.map(x => [x.key, x.move]), [['AAA-2026-02-10', '+12.3%'], ['AAA-2026-02-11', '+3.0%']]);
  assert.deepEqual(v.down.map(x => [x.symbol, x.date, x.move, x.closes]), [['BBB', '2026-02-10', '−20.0%', '100.00 → 80.00']]);
});
test('malformed rows are dropped, never repaired', () => {
  const v = bigMovesView({ as_of: 'soon', up: [null, m('', 5), { ...m('X', 5), date: 'Feb 10' }, { ...m('Y', NaN) }, m('OK', 5)], down: [] });
  assert.equal(v.asOf, null);
  assert.deepEqual(v.up.map(x => x.symbol), ['OK']);
  assert.deepEqual(v.down, []);
});
