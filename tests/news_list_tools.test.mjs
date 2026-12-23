import test from 'node:test';
import assert from 'node:assert/strict';
import { activeFilters, chunk, countNewerThan, csvCell, dividerIndex, parseFlags, parseLastSeen, sourceBreakdown, stepFocus, storiesToCsv, withFlag } from '../src/storyList.ts';

test('flags: only well-formed rows with a mark are kept', () => {
  const flags = parseFlags({ flags: [{ story_id: 'a', read: true, saved: false }, { story_id: 'b', read: false, saved: false }, { story_id: 7, read: true }, { read: true }, { story_id: 'c', saved: true }] });
  assert.deepEqual([...flags.keys()], ['a', 'c']);
  assert.deepEqual(flags.get('c'), { read: false, saved: true });
  assert.equal(parseFlags(null).size, 0);
  assert.equal(parseFlags({ flags: 'x' }).size, 0);
});

test('withFlag merges, removes empty flags and does not mutate', () => {
  const start = parseFlags({ flags: [{ story_id: 'a', read: true, saved: true }] });
  const next = withFlag(start, 'a', { read: false });
  assert.deepEqual(next.get('a'), { read: false, saved: true });
  assert.deepEqual(start.get('a'), { read: true, saved: true });
  assert.equal(withFlag(next, 'a', { saved: false }).has('a'), false);
  assert.deepEqual(withFlag(start, 'z', { read: true }).get('z'), { read: true, saved: false });
});

test('chunk keeps read-many calls within 500 ids', () => {
  const parts = chunk(Array.from({ length: 1201 }, (_, i) => i));
  assert.deepEqual(parts.map(part => part.length), [500, 500, 201]);
  assert.deepEqual(chunk([]), []);
});

test('csv cells are quoted and cannot start a spreadsheet formula', () => {
  assert.equal(csvCell('plain'), 'plain');
  assert.equal(csvCell('a,b'), '"a,b"');
  assert.equal(csvCell('say "hi"'), '"say ""hi"""');
  assert.equal(csvCell('=HYPERLINK("http://x")'), '"\'=HYPERLINK(""http://x"")"');
  for (const lead of ['+1', '-1', '@SUM(A1)', '\t=1']) assert.equal(csvCell(lead)[0] === "'" || csvCell(lead)[1] === "'", true, lead);
  assert.equal(csvCell('line\nbreak'), 'line break');
  assert.equal(csvCell(null), '');
});

test('csv export lists only the shown fields, missing ones stay empty', () => {
  const csv = storiesToCsv([{ id: '1', title: 'Chip maker, results', url: 'https://x.test/a', source: 'Wire', published_at: '2026-12-01T10:00:00Z', symbol: 'NVDA' }, { id: '2', title: '=cmd', url: '', source: '', published_at: '2026-12-01T09:00:00Z', symbol: '' }]);
  assert.equal(csv, 'published_at,source,tickers,title,url\r\n2026-12-01T10:00:00Z,Wire,NVDA,"Chip maker, results",https://x.test/a\r\n2026-12-01T09:00:00Z,,,\'=cmd,\r\n');
});

test('publisher counts split merged labels and report the newest date', () => {
  const rows = sourceBreakdown([
    { source: 'Reuters', published_at: '2026-12-01T10:00:00Z' },
    { source: 'Reuters · AP', published_at: '2026-12-01T12:00:00Z' },
    { source: '', published_at: '2026-12-01T08:00:00Z' },
    { source: 'AP', published_at: 'not a date' },
  ]);
  assert.deepEqual(rows.map(row => [row.source, row.count]), [['AP', 2], ['Reuters', 2], ['Source not stated', 1]]);
  assert.equal(rows[1].newest, '2026-12-01T12:00:00Z');
  assert.equal(rows[0].newest, '2026-12-01T12:00:00Z');
});

test('last-seen time must be a plausible past instant', () => {
  const now = Date.parse('2026-12-02T12:00:00Z');
  assert.equal(parseLastSeen(String(now - 1000), now), now - 1000);
  assert.equal(parseLastSeen(String(now + 3_600_000), now), null);
  assert.equal(parseLastSeen('abc', now), null);
  assert.equal(parseLastSeen(null, now), null);
  assert.equal(parseLastSeen('-5', now), null);
});

test('new-since divider sits before the first story at or before the last visit', () => {
  const list = ['2026-12-02T10:00:00Z', '2026-12-02T09:00:00Z', '2026-12-02T07:00:00Z'].map(published_at => ({ published_at }));
  const since = Date.parse('2026-12-02T08:00:00Z');
  assert.equal(countNewerThan(list, since), 2);
  assert.equal(dividerIndex(list, since), 2);
  assert.equal(dividerIndex(list, Date.parse('2026-12-02T11:00:00Z')), -1); // nothing new: no divider at the top
  assert.equal(dividerIndex(list, Date.parse('2026-12-01T00:00:00Z')), -1); // everything new: no divider at the end
  assert.equal(dividerIndex(list, null), -1);
  assert.equal(countNewerThan(list, null), 0);
});

test('active filters name only what differs from the default', () => {
  assert.deepEqual(activeFilters({ symbol: 'all', query: '  ', topic: 'all', readFilter: 'unread' }), [{ key: 'readFilter', label: 'Read state: unread' }]);
  assert.deepEqual(activeFilters({ symbol: 'NVDA', query: ' chips ' }).map(item => item.label), ['Company: NVDA', 'Search: chips']);
  assert.deepEqual(activeFilters({}), []);
});

test('keyboard focus starts at the ends, steps and stops at the ends', () => {
  const ids = ['a', 'b', 'c'];
  assert.equal(stepFocus(ids, '', 1), 'a');
  assert.equal(stepFocus(ids, '', -1), 'c');
  assert.equal(stepFocus(ids, 'a', -1), 'a');
  assert.equal(stepFocus(ids, 'c', 1), 'c');
  assert.equal(stepFocus(ids, 'b', 1), 'c');
  assert.equal(stepFocus(ids, 'gone', 1), 'a');
  assert.equal(stepFocus([], 'a', 1), '');
});
