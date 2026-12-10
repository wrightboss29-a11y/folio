import test from 'node:test';
import assert from 'node:assert/strict';
import { breadthView } from '../src/priceBreadthLogic.ts';

// Hand-built test data, not prices.
const data = () => ({
  as_of: '2026-03-10', stale: ['OLD'],
  day: { up: ['A', 'B'], down: ['C'], unchanged: [], no_back_to_back: ['D'] },
  average: { above: ['A'], not_above: ['B', 'C'], not_enough_history: ['D'] },
  extremes: { highs: ['A'], lows: [], not_enough_history: ['C', 'D'] },
});

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', 5, {}, { ...data(), day: null }, { ...data(), average: { above: 'A' } }, { ...data(), extremes: { ...data().extremes, highs: [1] } }])
    assert.equal(breadthView(bad), null);
});
test('summaries count each measure only over companies with enough data', () => {
  const v = breadthView(data());
  assert.equal(v.asOf, '2026-03-10');
  assert.equal(v.counted, 4);
  assert.deepEqual(v.stale, ['OLD']);
  assert.deepEqual(v.lines.map(l => l.summary), [
    '2 up · 1 down · 0 unchanged of 3 with back-to-back closes',
    'Above 50-session average: 1 of 3',
    'New 20-session highs: 1 · lows: 0 of 2',
  ]);
  assert.deepEqual(v.lines[0].groups.map(g => [g.label, g.symbols]), [['Up', ['A', 'B']], ['Down', ['C']], ['Unchanged', []], ['No back-to-back close', ['D']]]);
});
test('empty watchlist and bad date', () => {
  const v = breadthView({ as_of: 'soon', day: { up: [], down: [], unchanged: [], no_back_to_back: [] }, average: { above: [], not_above: [], not_enough_history: [] }, extremes: { highs: [], lows: [], not_enough_history: [] } });
  assert.equal(v.asOf, null);
  assert.equal(v.counted, 0);
  assert.deepEqual(v.stale, []);
});
