import test from 'node:test';
import assert from 'node:assert/strict';
import { lastDayKeys, publisherDayCounts, dayCountBars } from '../src/storyListInsights.ts';

const NOW = Date.parse('2026-12-02T17:00:00Z');

test('day keys end today and run oldest first, across a month boundary', () => {
  assert.deepEqual(lastDayKeys(3, NOW, 'America/New_York'), ['2026-11-30', '2026-12-01', '2026-12-02']);
  assert.deepEqual(lastDayKeys(4, Date.parse('2026-12-01T17:00:00Z'), 'America/New_York'), ['2026-11-28', '2026-11-29', '2026-11-30', '2026-12-01']);
});

test('counts per publisher per day; merged feeds count for each publisher; old and invalid dates are left out', () => {
  const items = [
    { source: 'Reuters', published_at: '2026-12-02T14:00:00Z' },
    { source: 'Reuters', published_at: '2026-12-02T15:00:00Z' },
    { source: 'Reuters · AP', published_at: '2026-12-01T15:00:00Z' },
    { source: 'AP', published_at: '2026-12-01T16:00:00Z' },
    { source: 'Reuters', published_at: '2026-11-01T16:00:00Z' },
    { source: 'Reuters', published_at: 'not a date' },
    { source: '', published_at: '2026-12-02T10:00:00Z' },
  ];
  assert.deepEqual(publisherDayCounts(items, 'Reuters', 3, NOW, 'America/New_York'), [0, 1, 2]);
  assert.deepEqual(publisherDayCounts(items, 'AP', 3, NOW, 'America/New_York'), [0, 2, 0]);
  assert.deepEqual(publisherDayCounts(items, 'Source not stated', 3, NOW, 'America/New_York'), [0, 0, 1]);
});

test('bars scale to the busiest day and keep empty days distinct', () => {
  assert.equal(dayCountBars([0, 1, 4, 8]), '·▁▄█');
  assert.equal(dayCountBars([0, 0]), '··');
  assert.equal(dayCountBars([]), '');
});
