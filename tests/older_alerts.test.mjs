import test from 'node:test';
import assert from 'node:assert/strict';
import { oldestCursor, olderAlertsPath, mergeOlderAlerts, applyLocalAlertAction } from '../src/olderAlerts.ts';

const alert = (id, created_at, extra = {}) => ({ id, symbol: 'AAA', kind: 'company', title: id, body: '', url: '', created_at, read_at: null, snoozed_until: null, ...extra });

test('cursor is the oldest (created_at, id) held, ties broken by id', () => {
  assert.equal(oldestCursor([]), null);
  const cursor = oldestCursor([alert('b', '2026-01-02'), alert('z', '2026-01-01'), alert('a', '2026-01-01')]);
  assert.deepEqual(cursor, { before_created_at: '2026-01-01', before_id: 'a' });
});

test('page path encodes the cursor', () => {
  assert.equal(olderAlertsPath({ before_created_at: '2026-01-01T00:00:00+00:00', before_id: 'a b' }, 50),
    '/api/alerts?limit=50&before_created_at=2026-01-01T00%3A00%3A00%2B00%3A00&before_id=a%20b');
});

test('merge keeps snapshot copies and drops repeats', () => {
  const snapshot = [alert('a', '2026-01-03', { read_at: 'x' })];
  const merged = mergeOlderAlerts(snapshot, [alert('a', '2026-01-03'), alert('c', '2026-01-01'), alert('b', '2026-01-02')]);
  assert.deepEqual(merged.map(item => item.id), ['a', 'b', 'c']);
  assert.equal(merged[0].read_at, 'x');
});

test('local action mirrors read, unread and snooze', () => {
  const now = Date.parse('2026-03-02T15:00:00Z');
  assert.equal(applyLocalAlertAction(alert('a', 'd'), 'read', now).read_at, '2026-03-02T15:00:00.000Z');
  assert.equal(applyLocalAlertAction(alert('a', 'd', { read_at: 'x' }), 'unread', now).read_at, null);
  assert.equal(applyLocalAlertAction(alert('a', 'd'), 'snooze', now).snoozed_until, '2026-03-02T16:00:00.000Z');
});
