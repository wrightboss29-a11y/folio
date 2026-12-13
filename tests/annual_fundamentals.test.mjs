import test from 'node:test';
import assert from 'node:assert/strict';
import { annualView, barHeights } from '../src/annualFundamentalsLogic.ts';

// Hand-built test payloads, not filings.
const y = (end, values, derived, missing = []) => ({ period_end: end, values, derived, missing });

test('garbage hides the panel', () => {
  for (const bad of [undefined, null, 'x', {}, { years: 'no' }]) assert.equal(annualView(bad), null);
});
test('rows show reported values, dashes for missing, and flag a split-sized share change', () => {
  const v = annualView({ name: 'AAA Inc', years: [
    y('2023-12-31', { revenue: 100e9, diluted_shares: 1e9 }, { revenue_growth_pct: null, gross_margin_pct: 60, share_change_pct: null }, ['gross_profit', 'net_income']),
    y('2024-12-31', { revenue: 150e9, diluted_shares: 10e9 }, { revenue_growth_pct: 50, gross_margin_pct: 61.25, share_change_pct: 900, share_change_check_split: true }),
    { period_end: 'bad' }] });
  assert.deepEqual(v.columns, ['2023-12-31', '2024-12-31']);
  const row = k => v.rows.find(r => r.key === k);
  assert.deepEqual(row('revenue').cells, ['$100.00B', '$150.00B']);
  assert.deepEqual(row('revenue_growth_pct').cells, ['—', '+50.0%']);
  assert.deepEqual(row('gross_margin_pct').cells, ['60.0%', '61.3%']);
  assert.deepEqual(row('share_change_pct').cells, ['—', '+900.0% *']);
  assert.match(row('share_change_pct').note, /split/);
  assert.deepEqual(v.missing, ['Gross profit: 2023']);
});
test('bar heights: gaps, zero line and negatives', () => {
  assert.deepEqual(barHeights([null, null]).map(b => b.gap), [true, true]);
  const b = barHeights([10, -10, null, 0]);
  assert.deepEqual(b.map(x => [x.h, x.negative, x.gap]), [[0.5, false, false], [0.5, true, false], [0, false, true], [0, false, false]]);
});
