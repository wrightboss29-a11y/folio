import test from 'node:test';
import assert from 'node:assert/strict';
globalThis.localStorage = { getItem: () => null, removeItem() {} };
globalThis.sessionStorage = { getItem: () => null };
globalThis.location = { protocol: 'http:', hostname: 'x' };
const { collectPresets, missingLocally, presetHash } = await import('../src/presetSync.ts');
const mk = o => ({ get length() { return Object.keys(o).length; }, key: i => Object.keys(o)[i], getItem: k => (k in o ? o[k] : null) });

test('collectPresets keeps folio-* only, drops secrets and long values', () => {
  const p = collectPresets(mk({ 'folio-theme': 'light', 'folio-api-key': 'x', 'other': '1', 'folio-big': 'a'.repeat(20001), 'folio-session-token': 't' }));
  assert.deepEqual(p, { 'folio-theme': 'light' });
});
test('missingLocally never overrides local values', () => {
  const r = missingLocally({ 'folio-theme': 'dark', 'folio-new': 'v', 'folio-secret': 's', 'bad': 'x' }, mk({ 'folio-theme': 'light' }));
  assert.deepEqual(r, { 'folio-new': 'v' });
});
test('presetHash is order independent', () => assert.equal(presetHash({ a: '1', b: '2' }), presetHash({ b: '2', a: '1' })));
test('device-only keys never sync; restore happens once per device', () => {
  assert.deepEqual(collectPresets(mk({ 'folio-ticker-notes-v1': '{}', 'folio-market-pinned-v1': '[]', 'folio-quick-search-recent-v1': '[]', 'folio-presets-restored-v1': 'x', 'folio-theme': 'dark' })), { 'folio-theme': 'dark' });
  assert.deepEqual(missingLocally({ 'folio-ticker-notes-v1': '{}', 'folio-new': 'v' }, mk({})), { 'folio-new': 'v' });
  assert.deepEqual(missingLocally({ 'folio-new': 'v' }, mk({ 'folio-presets-restored-v1': '2026-12-04' })), {});
});
