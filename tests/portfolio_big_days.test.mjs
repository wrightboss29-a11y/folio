import test from 'node:test';
import assert from 'node:assert/strict';
import { bigDaysView, signed } from '../src/portfolioBigDaysLogic.ts';

// Hand-built test rows, not market data.
const m = (date, pct, spy_pct = null) => ({ date, from: '2026-03-02', pct, spy_pct });

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', {}, { rises: [] }, { rises: 'no', falls: [] }]) assert.equal(bigDaysView(bad), null);
});
test('signs, real minus and dashes for a missing SPY close', () => {
  const v = bigDaysView({ start: '2026-01-02', end: '2026-03-09', sessions: 40, note: 'n', rises: [m('2026-03-03', 2.345, 1)], falls: [m('2026-03-04', -1.2), { date: 'bad', pct: 1 }] });
  assert.equal(v.reason, null);
  assert.deepEqual(v.rises.map(r => [r.date, r.pct, r.spy]), [['2026‑03‑03', '+2.35%', '+1.00%']]);
  assert.deepEqual(v.falls.map(r => [r.pct, r.spy]), [['−1.20%', '—']]);
  assert.equal(signed(-0.001), '0.00%');
});
test('reasons read in plain words', () => {
  assert.equal(bigDaysView({ rises: [], falls: [], reason: 'no_holdings' }).reason, 'No holdings with a quantity above zero yet.');
  assert.equal(bigDaysView({ rises: [], falls: [], reason: 'odd' }).reason, 'Not available right now.');
});
