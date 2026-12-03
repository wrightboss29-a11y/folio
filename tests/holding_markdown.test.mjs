import test from 'node:test';
import assert from 'node:assert/strict';
import { holdingMarkdown } from '../src/holdingMarkdownLogic.ts';

const base = { symbol: 'NVDA', name: 'NVIDIA | Corp', groups: ['Compute'], status: 'watching', verified: true, cik: null, indicators: {}, market_quote: null,
  quote: { date: '2026-03-02', close: 120.5, volume: 1, source: 'test', updated_at: '2026-03-02T21:00:00Z' },
  position: { quantity: 10, avg_cost: 100 }, metrics: { value: 1205, unrealized: 205, unrealized_pct: 20.5, day_change: -12, weight: 45.25 } };

test('summarises a holding from saved values only', () => {
  const text = holdingMarkdown(base, '2026-03-03');
  assert.match(text, /### NVDA · NVIDIA \\\| Corp/);
  assert.match(text, /\| Saved price \| \$120\.50 \(daily close 2026-03-02\) \|/);
  assert.match(text, /\| Profit \/ loss \| \+\$205\.00 \(\+20\.50%\) \|/);
  assert.match(text, /\| Today \| -\$12\.00 \|/);
  assert.match(text, /\| Share of priced holdings \| 45\.3% \|/);
  assert.match(text, /copied 2026-03-03/);
});

test('missing data stays a dash and no holding gives null', () => {
  const text = holdingMarkdown({ ...base, quote: null, metrics: null }, '2026-03-03');
  assert.match(text, /\| Saved price \| — \|/);
  assert.match(text, /\| Market value \| — \|/);
  assert.equal(holdingMarkdown({ ...base, position: null }, 'x'), null);
  assert.equal(holdingMarkdown({ ...base, position: { quantity: 0, avg_cost: 1 } }, 'x'), null);
});
