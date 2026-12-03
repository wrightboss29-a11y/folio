import test from 'node:test';
import assert from 'node:assert/strict';
import { checklistSteps, checklistComplete, markNotificationTested, readNotificationTested, readChecklistDismissed } from '../src/firstRunChecklistLogic.ts';

const memory = () => { const data = {}; return { getItem: k => data[k] ?? null, setItem: (k, v) => { data[k] = v; } }; };

test('steps are ticked only from real state', () => {
  const none = checklistSteps({ priceKeySaved: false, confirmedCompanies: 0, holdings: 0, notificationTested: false });
  assert.deepEqual(none.map(s => s.done), [false, false, false, false]);
  const some = checklistSteps({ priceKeySaved: true, confirmedCompanies: 3, holdings: 0, notificationTested: false });
  assert.deepEqual(some.map(s => s.done), [true, true, false, false]);
  assert.equal(checklistComplete(some), false);
  assert.equal(checklistComplete(checklistSteps({ priceKeySaved: true, confirmedCompanies: 1, holdings: 2, notificationTested: true })), true);
});

test('the notification test marker survives and tolerates broken storage', () => {
  const store = memory();
  assert.equal(readNotificationTested(store), false);
  markNotificationTested(store, new Date('2026-01-01T00:00:00Z'));
  assert.equal(readNotificationTested(store), true);
  const broken = { getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); } };
  assert.equal(readNotificationTested(broken), false);
  assert.doesNotThrow(() => markNotificationTested(broken));
  assert.equal(readChecklistDismissed(store), false);
  assert.equal(readChecklistDismissed(undefined), false);
});
