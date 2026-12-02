import test from 'node:test';
import assert from 'node:assert/strict';
import { olderCursor, olderUrl, mergeOlder } from '../src/olderNews.ts';

test('cursor is the oldest valid publish time minus one second', () => {
  assert.equal(olderCursor(['2026-11-30T10:00:05Z', 'bad', null, '2026-11-29T08:00:00Z']), '2026-11-29T07:59:59.000Z');
  assert.equal(olderCursor([]), null);
  assert.equal(olderCursor(['nope', undefined]), null);
});

test('url keeps the snapshot, groups by link and restricts to My stocks', () => {
  const url = new URL(olderUrl({ cursor: '2026-11-29T07:59:59.000Z', snapshot: 42, q: ' chips ', source: 'Reuters', symbols: ['aapl', 'AAPL', 'bad symbol', 'msft'] }), 'http://x');
  assert.equal(url.pathname, '/api/research/news');
  assert.equal(url.searchParams.get('as_of'), '2026-11-29T07:59:59.000Z');
  assert.equal(url.searchParams.get('snapshot'), '42');
  assert.equal(url.searchParams.get('unique'), '1');
  assert.equal(url.searchParams.get('offset'), '0');
  assert.equal(url.searchParams.get('q'), 'chips');
  assert.equal(url.searchParams.get('restrict'), '1');
  assert.deepEqual(url.searchParams.getAll('symbol'), ['AAPL', 'MSFT']);
});

test('whole market sends no restriction; My stocks with no stocks restricts to nothing', () => {
  const market = new URL(olderUrl({ cursor: 'c' }), 'http://x');
  assert.equal(market.searchParams.get('restrict'), null);
  assert.equal(market.searchParams.get('snapshot'), null);
  const none = new URL(olderUrl({ cursor: 'c', restrict: true }), 'http://x');
  assert.equal(none.searchParams.get('restrict'), '1');
  assert.deepEqual(none.searchParams.getAll('symbol'), []);
});

test('merge skips ids already shown', () => {
  assert.deepEqual(mergeOlder([{ id: 'a' }, { id: 'b' }], [{ id: 'b' }, { id: 'c' }]).map(item => item.id), ['a', 'b', 'c']);
});
