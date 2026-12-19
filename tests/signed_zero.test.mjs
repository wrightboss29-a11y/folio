import test from 'node:test';
import assert from 'node:assert/strict';
import { holdingMarkdown } from '../src/holdingMarkdownLogic.ts';
import { rangeView } from '../src/insightsLogic.ts';
import { historyChart } from '../src/roundFiveLogic.ts';
import { moversView } from '../src/roundTwoLogic.ts';
import { signedFixed } from '../src/panelFormat.ts';

test('a change that rounds to zero never shows a minus sign', () => {
  assert.equal(signedFixed(-0.004, 2), '0.00');
  assert.equal(signedFixed(-0.04, 1), '0.0');
  assert.equal(signedFixed(0.001, 2), '0.00');
  assert.equal(signedFixed(-0.006, 2), '-0.01');
  assert.equal(signedFixed(0.006, 2), '+0.01');
});

test('movers, 52-week range, holding markdown and value history use the rounded sign', () => {
  assert.equal(moversView({ gainers: [{ symbol: 'A', name: 'A', change_pct: -0.004, last: 10 }], losers: [], unpriced: 0 }).gainers[0].percent, '0.00%');
  const range = rangeView({ high_52w: 100, low_52w: 50, last: 99.97, from_high_pct: -0.03, from_low_pct: 0.04 });
  assert.equal(range.fromHigh, '0.0%');
  assert.equal(range.fromLow, '0.0%');
  assert.doesNotMatch(range.summary, /-0\.0|\+0\.0/);
  const item = { symbol: 'NVDA', name: 'NVDA', groups: [], status: 'watching', verified: true, cik: null, indicators: {}, market_quote: null,
    quote: { date: '2026-03-02', close: 100, volume: 1, source: 'test', updated_at: '2026-03-02T21:00:00Z' }, position: { quantity: 1, avg_cost: 100 },
    metrics: { value: 100, unrealized: -0.001, unrealized_pct: -0.004, day_change: -0.001, weight: 100 } };
  const text = holdingMarkdown(item, '2026-03-03');
  assert.match(text, /\| Profit \/ loss \| \$0\.00 \(0\.00%\) \|/);
  assert.match(text, /\| Today \| \$0\.00 \|/);
  const chart = historyChart({ points: [{ date: '2026-03-01', value: 100 }, { date: '2026-03-02', value: 99.999 }] }, 100, 50);
  assert.doesNotMatch(chart.summary, /-\$0\.00|-0\.00%/);
});
