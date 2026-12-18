import { test } from 'node:test';
import assert from 'node:assert/strict';
import { exportUiPrefs, highlightParts, notesMarkdown, parseUiPrefs, safeHttpUrl, sparkPoints, weekChange } from '../src/b5-research-logic.ts';

test('sparkline points scale to the series and stay flat for zero', () => {
  assert.equal(sparkPoints([0, 0], 10, 10), '0.0,9.0 10.0,9.0');
  assert.equal(sparkPoints([0, 2], 10, 10), '0.0,9.0 10.0,1.0');
  assert.equal(sparkPoints([]), '');
});

test('week change compares the last 7 days with the 7 before', () => {
  assert.deepEqual(weekChange([5, 1, 1, 1, 1, 1, 1, 1, 2, 0, 0, 0, 0, 0, 0]), { thisWeek: 2, lastWeek: 7 });
});

test('highlight splits case-insensitively without HTML', () => {
  assert.deepEqual(highlightParts('Chip chip <b>', 'CHIP'), [{ text: 'Chip', match: true }, { text: ' ', match: false }, { text: 'chip', match: true }, { text: ' <b>', match: false }]);
  assert.deepEqual(highlightParts('abc', ' '), [{ text: 'abc', match: false }]);
});

test('notes markdown lists notes, tags and diary with empty states', () => {
  const md = notesMarkdown([{ symbol: 'TEST', note: 'Watch margins', tags: ['q3'], updated_at: '2026-06-01' }], [], new Date('2026-06-02T00:00:00Z'));
  assert.match(md, /### TEST\n\nUpdated 2026-06-01 · Tags: q3\n\nWatch margins/);
  assert.match(md, /No diary entries\./);
});

test('UI preferences round-trip only known keys and never the server address', () => {
  const store = { 'folio-theme': 'dark', 'folio-server': 'https://x', 'folio-ticker-notes-v1': '{}' };
  const out = exportUiPrefs({ getItem: k => store[k] ?? null });
  assert.equal(out.count, 1);
  const parsed = parseUiPrefs(out.file.replace('"dark"', '"light"').replace('"items": {', '"items": {"folio-server":"evil",'));
  assert.deepEqual(parsed, { items: { 'folio-theme': 'light' } });
  assert.ok('error' in parseUiPrefs('{"format":"other","items":{}}'));
  assert.ok('error' in parseUiPrefs('nope'));
});

test('only http and https links are clickable', () => {
  assert.equal(safeHttpUrl('javascript:alert(1)'), undefined);
  assert.equal(safeHttpUrl('https://u:p@example.com/'), undefined);
  assert.equal(safeHttpUrl('http://example.com/a'), 'http://example.com/a');
});
