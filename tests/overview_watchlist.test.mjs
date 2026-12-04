import test from 'node:test';
import assert from 'node:assert/strict';
import { overviewOrder, overviewTabs } from '../src/overviewWatchlist.ts';

test('tabs come from the user groups and keep the active group visible', () => {
  const groups = ['Tier 1 · Compute', 'Mine', 'A', 'B', 'C', 'D'];
  assert.deepEqual(overviewTabs(groups, 'All groups').map(t => t.label), ['All companies', 'Compute', 'Mine', 'A', 'B']);
  assert.deepEqual(overviewTabs(groups, 'D').map(t => t.value), ['All groups', 'Tier 1 · Compute', 'Mine', 'A', 'B', 'D']);
  assert.deepEqual(overviewTabs([], 'Gone'), [{ value: 'All groups', label: 'All companies' }]);
});

test('order is held, then pinned in pin order, then the original order', () => {
  const items = [{ symbol: 'A' }, { symbol: 'B' }, { symbol: 'C', position: {} }, { symbol: 'D' }];
  assert.deepEqual(overviewOrder(items, ['D', 'B']).map(i => i.symbol), ['C', 'D', 'B', 'A']);
  assert.deepEqual(overviewOrder(items, []).map(i => i.symbol), ['C', 'A', 'B', 'D']);
});
