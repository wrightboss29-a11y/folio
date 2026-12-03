import test from 'node:test';
import assert from 'node:assert/strict';
import { capabilityRows, etTime, sessionLabel } from '../src/serviceStatusLogic.ts';

// 2026-12-04 is a Friday; 2026-12-07 a Monday. Inputs are UTC; New York is UTC-5 in December.
test('times are formatted in New York regardless of input offset', () => {
  assert.equal(etTime('2026-12-04T21:00:00+00:00'), '4:00 PM ET');
  assert.equal(etTime('2026-12-07T14:30:00Z', true), 'Mon 9:30 AM ET');
  assert.equal(etTime('nonsense'), null);
  assert.equal(etTime(null), null);
});

test('session labels for each phase', () => {
  assert.equal(sessionLabel({ phase: 'open', close_at: '2026-12-04T21:00:00+00:00', early_close: false }).label, 'Market open · closes 4:00 PM ET');
  assert.equal(sessionLabel({ phase: 'open', close_at: '2026-11-27T18:00:00+00:00', early_close: true }).label, 'Market open · early close 1:00 PM ET');
  assert.equal(sessionLabel({ phase: 'pre_market', open_at: '2026-12-04T14:30:00+00:00', next_open_at: '2026-12-04T14:30:00+00:00' }).label, 'Pre-market · opens 9:30 AM ET');
  const after = sessionLabel({ phase: 'after_hours', open_at: '2026-12-07T14:30:00Z', next_open_at: '2026-12-07T14:30:00Z', extended_hours_note: 'Typical venue hours.' });
  assert.equal(after.label, 'After hours');
  assert.equal(after.title, 'After hours · opens Mon 9:30 AM ET. Typical venue hours.');
  assert.equal(sessionLabel({ phase: 'closed', next_open_at: '2026-12-07T14:30:00Z' }).label, 'Closed · opens Mon 9:30 AM ET');
});

test('unavailable phase, failed request and broken times never invent hours', () => {
  for (const s of [null, { phase: 'unavailable' }, {}]) assert.deepEqual(sessionLabel(s), { phase: 'unavailable', label: 'Session hours unavailable', title: 'Session hours unavailable' });
  assert.equal(sessionLabel({ phase: 'open', close_at: null }).label, 'Market open');
  assert.equal(sessionLabel({ phase: 'closed', next_open_at: 'bad' }).label, 'Closed');
});

test('capability rows: names, reasons, unknown keys and backup', () => {
  const rows = capabilityRows({
    version: '0.3.0', network: false,
    features: { push: { available: true, reason: null }, local_ai: { available: false, reason: 'No local model is chosen.' }, new_thing: { available: false, reason: null } },
    auto_backup: { enabled: true, keep: 7, reason: null },
  });
  assert.deepEqual(rows.map(r => [r.name, r.available, r.detail]), [
    ['Background network checks', false, 'The service was started without network access (local preview).'],
    ['Push notifications', true, null],
    ['Local AI', false, 'No local model is chosen.'],
    ['New thing', false, 'No reason given.'],
    ['Automatic daily backups', true, 'Keeping 7 daily backups.'],
  ]);
  assert.deepEqual(capabilityRows(null), []);
});
