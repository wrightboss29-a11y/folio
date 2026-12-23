import test from 'node:test';
import assert from 'node:assert/strict';
import { upDownView } from '../src/portfolioUpDownLogic.ts';

// Hand-built test rows, not market data.
const r = (symbol, up, down, flat = 0) => ({ symbol, name: symbol + ' Inc', up, down, flat, avg_up_pct: up ? 1.234 : null, avg_down_pct: down ? -0.5 : null,
  best_pct: up ? 3 : null, best_date: up ? '2026-01-05' : null, worst_pct: down ? -2 : null, worst_date: down ? '2026-02-05' : null });

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', {}, { rows: 'no' }]) assert.equal(upDownView(bad), null);
});
test('rows read with signs, dashes and a plain line when there are no sessions', () => {
  const v = upDownView({ as_of: '2026-03-09', note: 'n', rows: [r('AAA', 120, 110, 2), r('NEW', 0, 0), { symbol: 'BAD', up: -1, down: 0, flat: 0 }] });
  assert.deepEqual(v.rows.map(x => [x.symbol, x.up, x.down, x.avgUp, x.avgDown, x.range]), [
    ['AAA', '120', '110', '+1.23%', '−0.50%', 'best +3.00% on 2026‑01‑05 · worst −2.00% on 2026‑02‑05 · 2 unchanged'],
    ['NEW', '0', '0', '—', '—', 'no back-to-back saved closes in this period'],
  ]);
  const late = upDownView({ as_of: '2026-03-09', rows: [{ ...r('OLD', 1, 0), last_date: '2026-01-05' }] });
  assert.match(late.rows[0].range, /saved closes end 2026\u201101\u201105$/);
  assert.equal(upDownView({ rows: [], reason: 'no_holdings' }).reason, 'No holdings with a quantity above zero yet.');
});
