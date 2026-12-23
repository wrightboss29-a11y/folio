import test from 'node:test';
import assert from 'node:assert/strict';
import { monthlyView, monthLabel } from '../src/portfolioMonthlyLogic.ts';

const row = { month: '2026-11', start: '2026-10-30', end: '2026-11-30', portfolio_pct: 3.456, benchmark_pct: 5, partial: false };
const ok = { months: 12, benchmark: 'SPY', rows: [row], note: 'Price only.' };

test('an older service or garbage hides the panel', () => {
  for (const bad of [undefined, null, 'x', {}, { benchmark: 'SPY' }, { benchmark: 'SPY', rows: 'x' }]) assert.equal(monthlyView(bad), null);
});
test('month labels come from the string, not a Date', () => {
  assert.equal(monthLabel('2026-11'), 'Nov 2026');
  assert.equal(monthLabel('2027-01'), 'Jan 2027');
  assert.equal(monthLabel('2026-13'), '2026-13');
});
test('rows with signed percents and the gap in points', () => {
  assert.deepEqual(monthlyView(ok), { ok: true, note: 'Price only.', footnotes: [],
    rows: [{ key: '2026-11', month: 'Nov 2026', holdings: '+3.46%', benchmark: '+5.00%', gap: '−1.54', partial: false }] });
  assert.equal(monthlyView({ ...ok, rows: [{ ...row, portfolio_pct: 5 }] }).rows[0].gap, '0.00');
});
test('a partial month gets a marker and a footnote; bad rows dropped', () => {
  const v = monthlyView({ ...ok, rows: [row, { ...row, month: '2026-10', start: '2026-10-14', partial: true }, { ...row, portfolio_pct: null }, null] });
  assert.deepEqual(v.rows.map(r => [r.month, r.partial]), [['Nov 2026', false], ['Oct 2026', true]]);
  assert.deepEqual(v.footnotes, ['* Oct 2026 starts on 2026-10-14, the first shared close that month']);
});
test('missing data explains itself and shows no numbers', () => {
  const v = monthlyView({ ...ok, rows: [], reason: 'no_benchmark' });
  assert.equal(v.ok, false);
  assert.match(v.message, /SPY has no saved daily closes/);
  assert.equal(monthlyView({ ...ok, rows: [], reason: 'odd' }).message, 'No monthly figures are available yet.');
});
