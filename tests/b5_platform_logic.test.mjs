import test from 'node:test';
import assert from 'node:assert/strict';
import { viewSlug, entryScript, clockSkewText, reasonText, ignoredError, pushEntry, pathOnly, supportText } from '../src/b5-platform-logic.ts';

test('viewSlug matches the ?view= routes App.tsx reads', () => {
  assert.equal(viewSlug('Options Lab'), 'options-lab');
  assert.equal(viewSlug('Overview'), 'overview');
});

test('entryScript finds the built module script', () => {
  assert.equal(entryScript('<head><script type="module" crossorigin src="/assets/index-DB7.js"></script>'), '/assets/index-DB7.js');
  assert.equal(entryScript('<html></html>'), null);
});

test('clockSkewText ignores small differences and words large ones', () => {
  assert.equal(clockSkewText(90000), null);
  assert.equal(clockSkewText(-90000), null);
  assert.match(clockSkewText(5 * 60000), /5 minutes ahead of/);
  assert.match(clockSkewText(-3 * 3600000), /3 hours behind/);
});

test('reasonText handles errors, strings and objects', () => {
  assert.equal(reasonText(new Error('boom')), 'boom');
  assert.equal(reasonText('plain'), 'plain');
  assert.equal(reasonText({ a: 1 }), '{"a":1}');
  assert.equal(reasonText(undefined), 'undefined');
});

test('ignoredError skips browser noise only', () => {
  assert.ok(ignoredError('ResizeObserver loop completed with undelivered notifications.'));
  assert.ok(ignoredError('Script error.'));
  assert.ok(!ignoredError('TypeError: x is undefined'));
});

test('pushEntry keeps the newest entries and skips an immediate repeat', () => {
  let list = [];
  for (let i = 0; i < 25; i++) list = pushEntry(list, { at: i, text: 'e' + i });
  assert.equal(list.length, 20);
  assert.equal(list[0].text, 'e5');
  assert.equal(pushEntry(list, { at: 99, text: 'e24' }), list);
});

test('pathOnly drops query strings that may hold tickers', () => {
  assert.equal(pathOnly('/api/news?symbol=NVDA'), '/api/news');
});

test('supportText lists errors and requests with fixed times', () => {
  const text = supportText({ now: 0, section: 'News', online: true, storageBlocked: false, userAgent: 'UA', screen: '1280×800', theme: 'dark', monitor: '0.3.0', build: '/assets/index-x.js', clock: null, errors: [{ at: 1000, text: 'boom' }], failedRequests: [] });
  assert.match(text, /Section: News/);
  assert.match(text, /- 1970-01-01T00:00:01.000Z boom/);
  assert.match(text, /Failed requests:\n- none/);
  assert.doesNotMatch(text, /symbol=/);
});
