import test from 'node:test';
import assert from 'node:assert/strict';
import { snapshotStatusLine, snapshotView } from '../src/snapshotSettingsLogic.ts';

// Hand-built test payloads, not market data.
test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', {}, { enabled: 'yes', folder: '' }, { enabled: true }]) assert.equal(snapshotView(bad), null);
});
test('status line: off, needs a folder, waiting, written, failed', () => {
  const v = (o) => snapshotView({ enabled: false, folder: '', last_closed_session: '2026-03-09', last: null, ...o });
  assert.equal(snapshotStatusLine(v({})), 'Choose a folder to turn this on.');
  assert.match(snapshotStatusLine(v({ folder: '/x' })), /^Off\./);
  assert.equal(snapshotStatusLine(v({ folder: '/x', enabled: true })), 'Waiting for the next close.');
  assert.equal(snapshotStatusLine(v({ folder: '/x', enabled: true, last: { status: 'ok', message: 'Wrote a.json and a.md.', last_attempt: '2026-03-09T22:01:00+00:00' } })), 'Wrote a.json and a.md.');
  assert.equal(snapshotStatusLine(v({ folder: '/x', last: { status: 'error', message: 'Could not write to that folder.' } })), 'Could not write to that folder.');
});
test('a bad session date is dropped, not shown', () => {
  assert.equal(snapshotView({ enabled: false, folder: '', last_closed_session: 'soon', last: null }).session, null);
});
