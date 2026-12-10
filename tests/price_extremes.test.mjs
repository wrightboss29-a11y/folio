import test from 'node:test';
import assert from 'node:assert/strict';
import { extremesView } from '../src/priceExtremesLogic.ts';

// Hand-built test rows, not market data.
const r = (symbol, kind, date = '2026-03-09') => ({ symbol, name: symbol + ' Inc', kind, sessions: 250, close: 359, prev_extreme: 358, prev_date: '2026-03-08', date, first_date: '2025-07-03' });

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', {}, { rows: 'no' }]) assert.equal(extremesView(bad), null);
});
test('labels say which window and kind, and flag a close behind the newest', () => {
  const v = extremesView({ as_of: '2026-03-09', rows: [r('UP', 'high'), r('DN', 'low', '2026-03-06'), r('BAD', 'middle'), { symbol: 'X' }] });
  assert.deepEqual(v.rows.map(x => [x.symbol, x.close, x.label, x.detail]), [
    ['UP', '359.00', '250‑session high', 'previous high 358.00 on 2026‑03‑08 · window from 2025‑07‑03'],
    ['DN', '359.00', '250‑session low', 'previous low 358.00 on 2026‑03‑08 · window from 2025‑07‑03 · close of 2026‑03‑06'],
  ]);
});
