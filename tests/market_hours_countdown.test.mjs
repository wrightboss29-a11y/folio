import test from 'node:test';
import assert from 'node:assert/strict';
import { sessionCountdown, formatCountdown } from '../src/marketStatus.ts';

// 2026-12-02 is a Wednesday; New York is on standard time (UTC-5).
test('inside regular hours it counts down to the 4:00 PM close', () => {
  assert.deepEqual(sessionCountdown(Date.parse('2026-12-02T16:30:00Z')), { state: 'regular', minutes: 270 });
});
test('before the open it counts to 9:30 AM the same day', () => {
  assert.deepEqual(sessionCountdown(Date.parse('2026-12-02T12:00:00Z')), { state: 'outside', minutes: 150 });
});
test('Friday evening and Saturday count to Monday 9:30 AM', () => {
  assert.deepEqual(sessionCountdown(Date.parse('2026-12-04T22:00:00Z')), { state: 'outside', minutes: 3870 });
  assert.deepEqual(sessionCountdown(Date.parse('2026-12-05T15:00:00Z')), { state: 'outside', minutes: 2850 });
});
test('after the close on a weekday counts to the next morning', () => {
  assert.deepEqual(sessionCountdown(Date.parse('2026-12-02T22:00:00Z')), { state: 'outside', minutes: 1440 + 570 - 1020 });
});
test('countdown wording', () => {
  assert.equal(formatCountdown(0), '0 min'); assert.equal(formatCountdown(45), '45 min');
  assert.equal(formatCountdown(134), '2 h 14 min'); assert.equal(formatCountdown(180), '3 h');
  assert.equal(formatCountdown(3870), '2 days');
});
