import test from 'node:test';
import assert from 'node:assert/strict';
import { vsBenchmarkView } from '../src/portfolioBenchmarkLogic.ts';

const ok = { days: 90, benchmark: 'SPY', start: '2026-09-01', end: '2026-12-04', sessions: 66, portfolio_pct: 12.345, benchmark_pct: 4.5, note: 'Price only.' };

test('an older service or garbage hides the panel', () => {
  for (const bad of [undefined, null, 'x', {}, { benchmark: 'SPY' }]) assert.equal(vsBenchmarkView(bad), null);
});
test('both returns, the gap in points and the shared dates', () => {
  assert.deepEqual(vsBenchmarkView(ok), { ok: true, holdings: '+12.35%', benchmark: '+4.50%', gap: '7.85 points above SPY', range: '2026-09-01 to 2026-12-04 · 66 shared closes', note: 'Price only.', rows: [], falls: '' });
  assert.equal(vsBenchmarkView({ ...ok, portfolio_pct: -3, benchmark_pct: 2 }).gap, '5.00 points below SPY');
  assert.equal(vsBenchmarkView({ ...ok, portfolio_pct: 2, benchmark_pct: 2 }).gap, 'The same as SPY');
});
test('missing data explains itself and shows no numbers', () => {
  const v = vsBenchmarkView({ ...ok, portfolio_pct: null, benchmark_pct: null, start: null, end: null, sessions: 0, reason: 'no_benchmark' });
  assert.equal(v.ok, false);
  assert.match(v.message, /SPY has no saved daily closes/);
  assert.equal(vsBenchmarkView({ ...ok, portfolio_pct: null, reason: 'odd' }).message, 'No comparison is available for this range.');
});
test('each holding with its gap to SPY in points; bad rows dropped', () => {
  const v = vsBenchmarkView({ ...ok, holdings: [{ symbol: 'BBB', pct: 10, points: 6.25 }, { symbol: 'AAA', pct: 2 }, { symbol: 'CCC', pct: null }, null] });
  assert.deepEqual(v.rows, [{ symbol: 'BBB', change: '+10.00%', vs: '+5.50', adds: '+6.25' }, { symbol: 'AAA', change: '+2.00%', vs: '−2.50', adds: '—' }]); // no points from an older service
});
test('largest falls when the service sends them', () => {
  assert.equal(vsBenchmarkView({ ...ok, portfolio_max_fall_pct: -8.123, benchmark_max_fall_pct: 0 }).falls,
    'Largest fall on the shared closes (dates missing a close are skipped): −8.12% for your holdings, 0.00% for SPY');
});
