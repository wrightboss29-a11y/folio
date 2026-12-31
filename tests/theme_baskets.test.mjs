import test from 'node:test';
import assert from 'node:assert/strict';
import { basketsView } from '../src/themeBasketsLogic.ts';

// Hand-built test payload, not market data.
const data = {
  as_of: '2026-03-09', windows: [{ key: '1W', start: '2026-03-02', end: '2026-03-09' }, { key: '1Y', start: null, end: '2026-03-09' }],
  benchmarks: { SPY: { '1W': 1.0, '1Y': null }, SMH: { '1W': -2.5, '1Y': null } },
  baskets: [{ name: 'AI', members: 3, windows: {
    '1W': { pct: 4.25, used: 3, skipped: ['LATE'], top: [{ symbol: 'AAA', pct: 9 }], bottom: [{ symbol: 'BBB', pct: -3 }] },
    '1Y': { reason: 'not_enough_history' } } }, { windows: {} }],
};
test('garbage hides the panel', () => {
  for (const bad of [undefined, null, 'x', {}, { as_of: '2026-03-09', windows: [], benchmarks: {}, baskets: [] }]) assert.equal(basketsView(bad, '1W'), null);
});
test('benchmarks first, dashes for missing, reasons for baskets, gap to SPY and contributors follow the window', () => {
  const v = basketsView(data, '1W');
  assert.deepEqual(v.rows.map(r => r.key), ['SPY', 'SMH', 'AI']);
  assert.deepEqual(v.rows[0].cells, ['+1.0%', '—']);
  assert.deepEqual(v.rows[1].cells, ['-2.5%', '—']);
  assert.deepEqual(v.rows[2].cells, ['+4.3%', 'not enough history']);
  assert.equal(v.rows[2].vsSpy, '+3.3 pts vs SPY');
  assert.match(v.rows[2].detail, /Best: AAA \+9\.0%.*Weakest: BBB -3\.0%.*skipped.*LATE/);
  assert.equal(basketsView(data, '1Y').rows[2].detail, '');
});
