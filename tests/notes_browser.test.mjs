import test from 'node:test';
import assert from 'node:assert/strict';
import { filterNotes, tagCounts } from '../src/notesBrowserLogic.ts';

const notes = [
  { symbol: 'AAPL', note: 'a', tags: ['Core', 'ai'], updated_at: '2026-01-02T00:00:00+00:00' },
  { symbol: 'MSFT', note: 'b', tags: ['core'], updated_at: '2026-01-03T00:00:00+00:00' },
  { symbol: 'NVDA', note: 'c', tags: ['AI', 'ai'], updated_at: '2026-01-04T00:00:00+00:00' },
  { symbol: 'KO', note: 'd', tags: [], updated_at: '2026-01-05T00:00:00+00:00' },
];

test('tag counts are case-insensitive, once per note, most used first', () => {
  assert.deepEqual(tagCounts(notes), [{ tag: 'ai', count: 2 }, { tag: 'Core', count: 2 }]);
  assert.deepEqual(tagCounts([]), []);
});

test('filter keeps notes with the tag (any case); no tag keeps all', () => {
  assert.deepEqual(filterNotes(notes, 'CORE').map(n => n.symbol), ['AAPL', 'MSFT']);
  assert.deepEqual(filterNotes(notes, 'ai').map(n => n.symbol), ['AAPL', 'NVDA']);
  assert.equal(filterNotes(notes, null).length, 4);
  assert.deepEqual(filterNotes(notes, 'none'), []);
});
