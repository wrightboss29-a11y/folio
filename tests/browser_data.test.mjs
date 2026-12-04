import test from 'node:test';
import assert from 'node:assert/strict';
import { exportBrowserData, parseBrowserData } from '../src/browserDataLogic.ts';

const store = (obj) => ({ getItem: (k) => (k in obj ? obj[k] : null) });

test('export includes only the known keys that have data', () => {
  const { file, count } = exportBrowserData(store({ 'folio-ticker-notes-v1': '{"NVDA":{}}', 'folio-theme': 'dark', 'folio-pinned-symbols-v1': '' }), new Date('2026-12-04T00:00:00Z'));
  assert.equal(count, 1);
  assert.deepEqual(Object.keys(JSON.parse(file).items), ['folio-ticker-notes-v1']);
  assert.equal(exportBrowserData(undefined).count, 0);
});

test('a saved file round-trips and unknown or non-JSON entries are dropped', () => {
  const { file } = exportBrowserData(store({ 'folio-news-reading-list-v1': '[1]', 'folio-pinned-symbols-v1': '["A"]' }));
  assert.deepEqual(parseBrowserData(file), { items: { 'folio-news-reading-list-v1': '[1]', 'folio-pinned-symbols-v1': '["A"]' } });
  const messy = JSON.stringify({ format: 'folio-browser-data', items: { 'folio-session': '"token"', 'folio-theme': '"dark"', 'folio-ticker-notes-v1': 'not json', 'folio-pinned-symbols-v1': 5 } });
  assert.ok('error' in parseBrowserData(messy));
});

test('other files are refused', () => {
  assert.ok('error' in parseBrowserData('nope'));
  assert.ok('error' in parseBrowserData('{"format":"other","items":{}}'));
  assert.ok('error' in parseBrowserData('[]'));
});
