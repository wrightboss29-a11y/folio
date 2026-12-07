import test from 'node:test';
import assert from 'node:assert/strict';
import { volatilityView } from '../src/priceVolatilityLogic.ts';

// Hand-built test rows, not market data.
const r = (symbol, date = '2026-03-09', rank_pct = 90) => ({ symbol, name: symbol + ' Inc', date, now_pct: 2.5, low_pct: 0.8, median_pct: 1.234, high_pct: 3, readings: 240, rank_pct });

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', {}, { rows: 'no' }]) assert.equal(volatilityView(bad), null);
});
test('rows read as percentages and flag closes that end early', () => {
  const v = volatilityView({ as_of: '2026-03-09', note: 'n', rows: [r('AAA'), r('BBB', '2026-03-06', 12.6), r('BAD', '2026-03-09', 140), { symbol: 'X' }] });
  assert.deepEqual(v.rows.map(x => [x.symbol, x.now, x.usual, x.span, x.rank, x.behind]), [
    ['AAA', '2.50%', '1.23%', '0.80% to 3.00%', '90%', ''],
    ['BBB', '2.50%', '1.23%', '0.80% to 3.00%', '13%', 'saved closes end 2026‑03‑06'],
  ]);
});
