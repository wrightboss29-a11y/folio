import test from 'node:test';
import assert from 'node:assert/strict';
import { driftView } from '../src/leveragedDriftLogic.ts';

// Hand-built test payload, not market data.
const data = { windows: ['1M', '3M'], note: 'n', rows: [
  { symbol: 'MULL', name: 'Micron 2x', underlying: 'MU', multiple: 2, windows: {
    '1M': { fund_pct: -6, simple_pct: -2, model_pct: -4, gap_pts: -4 }, '3M': { reason: 'not_enough_history' } } },
  { symbol: 'AMZU', underlying: 'AMZN', multiple: 2, windows: { '1M': { reason: 'no_stock_prices' } } },
  { symbol: 'BAD' }] };
test('garbage hides the panel', () => {
  for (const bad of [undefined, null, 'x', {}, { windows: [], rows: 'no' }]) assert.equal(driftView(bad), null);
});
test('numbers only when the span has them; otherwise the reason; bad rows dropped', () => {
  const v = driftView(data);
  assert.deepEqual(v.rows.map(r => r.symbol), ['MULL', 'AMZU']);
  assert.equal(v.rows[0].label, '2× MU');
  assert.deepEqual(v.rows[0].cells[0], { main: 'Fund -6.0%', sub: '2× stock -2.0% · gap -4.0 pts · daily-reset model -4.0%', reason: '' });
  assert.equal(v.rows[0].cells[1].reason, 'Not enough saved history');
  assert.equal(v.rows[1].cells[0].reason, 'No saved prices for the stock');
  assert.equal(v.rows[1].cells[1].reason, 'Not available');
});
