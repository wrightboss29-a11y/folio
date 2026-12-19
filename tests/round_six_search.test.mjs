import test from 'node:test';
import assert from 'node:assert/strict';
import { groupResults, parseTags, searchPath, tagProblem } from '../src/roundSixLogic.ts';

test('search path waits for 2 characters and encodes the query', () => {
  assert.equal(searchPath(' a ', 'all'), null);
  assert.equal(searchPath('x'.repeat(101), 'all'), null);
  assert.equal(searchPath(' r&d ', 'notes'), '/api/search?q=r%26d&scope=notes&limit=20');
});

test('tags are trimmed, de-duplicated case-insensitively and checked against service limits', () => {
  assert.deepEqual(parseTags(' Core, ,core,AI ,  '), ['Core', 'AI']);
  assert.equal(tagProblem(['a']), '');
  assert.match(tagProblem(Array.from({ length: 11 }, (_, i) => `t${i}`)), /at most 10/);
  assert.match(tagProblem(['x'.repeat(31)]), /longer than 30/);
});

test('results are grouped, empty groups dropped, missing dates kept null', () => {
  assert.deepEqual(groupResults(null), []);
  assert.deepEqual(groupResults({ query: 'zz', tickers: [], events: [] }), []);
  const groups = groupResults({ query: 'ac', tickers: [{ symbol: 'ACME', name: 'Acme', status: 'archived' }],
    events: [{ id: 'e1', symbol: null, kind: 'news', title: 'Acme filing', published_at: null, occurs_at: null }],
    alerts: [{ id: 3, symbol: 'ACME', kind: 'price', title: 'Moved', created_at: '2026-12-01T10:00:00Z', read_at: null }] });
  assert.deepEqual(groups.map(g => g.label), ['Tickers', 'Events', 'Alerts']);
  assert.equal(groups[0].rows[0].detail, 'Acme · archived');
  assert.equal(groups[0].rows[0].date, undefined);
  assert.equal(groups[1].rows[0].date, null);
  assert.equal(groups[1].rows[0].symbol, null);
  assert.equal(groups[2].rows[0].date, '2026-12-01');
});

test('timestamp rows show the date in the user timezone, not the UTC date', () => {
  const result = { query: 'ac', tickers: [], events: [], notes: [{ symbol: 'ACME', note: 'x', tags: [], updated_at: '2026-12-05T01:30:00+00:00' }] };
  const row = groupResults(result, 'America/New_York').find(g => g.label === 'Folio notes').rows[0];
  assert.equal(row.date, '2026-12-04');
  assert.equal(groupResults(result).find(g => g.label === 'Folio notes').rows[0].date, '2026-12-05');
});
