import test from 'node:test';
import assert from 'node:assert/strict';
import { toggleDay, visibleAlertIds, snoozeHoursUntilDate } from '../src/alertTools.ts';

test('toggling a day collapses and reopens it without changing the old set', () => {
  const open = new Set();
  const closed = toggleDay(open, '2026-03-10');
  assert.equal(closed.has('2026-03-10'), true);
  assert.equal(open.size, 0);
  assert.equal(toggleDay(closed, '2026-03-10').size, 0);
});

test('j/k only reach alerts under open days', () => {
  const groups = [{ day: 'a', alerts: [{ id: '1' }, { id: '2' }] }, { day: 'b', alerts: [{ id: '3' }] }];
  assert.deepEqual(visibleAlertIds(groups, new Set()), ['1', '2', '3']);
  assert.deepEqual(visibleAlertIds(groups, new Set(['a'])), ['3']);
  assert.deepEqual(visibleAlertIds(groups, new Set(['a', 'b'])), []);
});

test('snooze until a date lasts until 9:00 that morning on this device', () => {
  const now = new Date(2026, 2, 10, 12, 0, 0).getTime();
  assert.equal(snoozeHoursUntilDate('2026-03-11', now), 21);
  assert.equal(snoozeHoursUntilDate('2026-03-10', now), null); // 9:00 today has passed
  assert.equal(snoozeHoursUntilDate('2026-03-09', now), null);
  assert.equal(snoozeHoursUntilDate('2026-05-01', now), null); // more than 30 days away
  assert.equal(snoozeHoursUntilDate('2026-02-31', now), null);
  assert.equal(snoozeHoursUntilDate('03/11/2026', now), null);
  assert.equal(snoozeHoursUntilDate('', now), null);
});

test('date input values use device time with zero padding', async () => {
  const { dateInputValue } = await import('../src/alertTools.ts');
  assert.equal(dateInputValue(new Date(2026, 0, 5, 23, 30).getTime()), '2026-01-05');
  assert.equal(dateInputValue(new Date(2026, 11, 31, 0, 5).getTime()), '2026-12-31');
});
