import test from 'node:test';
import assert from 'node:assert/strict';
import { formatShortDateTime } from '../src/marketTime.ts';

const old = (stamp, timeZone) => new Date(stamp).toLocaleString('en-US', { timeZone, month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });

test('matches the per-call formatting it replaces, in several zones', () => {
  for (const zone of ['America/New_York', 'Europe/London', 'Asia/Tokyo']) {
    assert.equal(formatShortDateTime('2026-12-02T20:45:00Z', zone), old('2026-12-02T20:45:00Z', zone));
  }
  assert.match(formatShortDateTime('2026-12-02T20:45:00Z', 'America/New_York'), /^Dec 2, 3:45\sPM$/); // newer ICU uses a narrow no-break space
});

test('bad input is explicit, not a crash', () => {
  assert.equal(formatShortDateTime('not a date', 'America/New_York'), 'Time unavailable');
  assert.match(formatShortDateTime('2026-12-02T20:45:00Z', 'Not/AZone'), /Dec [23]/);
});
