import test from 'node:test';
import assert from 'node:assert/strict';
import { durationText, isB5Alerts, snoozeTargets, unreadAge, whenAlertsArrive } from '../src/b5-alerts-logic.ts';

// TEST data only.
test('alerts are binned by hour and weekday in the given zone', () => {
  const r = whenAlertsArrive(['2026-12-07T14:30:00Z', '2026-12-07T15:10:00Z', 'bad', '2026-12-13T03:00:00Z'], 'America/New_York');
  assert.equal(r.hours[9], 1);
  assert.equal(r.hours[10], 1);
  assert.equal(r.hours[22], 1); // Sunday 03:00 UTC is Saturday 22:00 in New York
  assert.deepEqual(r.weekdays, [2, 0, 0, 0, 0, 1, 0]);
  assert.equal(r.skipped, 1);
  assert.equal(whenAlertsArrive(['2026-12-07T14:30:00Z'], 'Not/AZone').hours[14], 1);
});
test('durations read in words', () => {
  assert.deepEqual([durationText(null), durationText(0.5), durationText(45), durationText(61), durationText(2 * 1440)], ['—', 'under a minute', '45 minutes', '1 hour', '2 days']);
  assert.equal(unreadAge('2026-12-10T10:00:00Z', Date.parse('2026-12-10T13:00:00Z')), '3 hours');
  assert.equal(unreadAge(null, 0), '—');
});
test('snooze targets skip read, snoozed and macro alerts', () => {
  const now = Date.parse('2026-12-10T12:00:00Z');
  const a = (id, symbol, over = {}) => ({ id, symbol, kind: 'k', title: '', body: '', url: '', created_at: '', read_at: null, snoozed_until: null, ...over });
  assert.deepEqual(snoozeTargets([a('1', 'aaa'), a('2', 'AAA'), a('3', 'BBB'), a('4', 'BBB', { read_at: 'x' }), a('5', 'CCC', { snoozed_until: '2026-12-11T00:00:00Z' }), a('6', 'MACRO')], now),
    [{ symbol: 'AAA', ids: ['1', '2'] }, { symbol: 'BBB', ids: ['3'] }]);
});
test('shape check', () => {
  assert.equal(isB5Alerts({}), false);
  assert.equal(isB5Alerts({ created: [], repeats: [] }), true);
});
