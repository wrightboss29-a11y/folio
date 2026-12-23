import test from 'node:test';
import assert from 'node:assert/strict';
import { countdownLabel, daysUntil } from '../src/eventCountdownLogic.ts';

const NY = 'America/New_York';

test('counts calendar days in the chosen time zone', () => {
  const now = new Date('2026-03-10T15:00:00Z'); // 11:00 in New York
  assert.equal(countdownLabel('2026-03-10T21:00:00Z', now, NY), 'Today');
  assert.equal(countdownLabel('2026-03-11T13:00:00Z', now, NY), 'Tomorrow');
  assert.equal(countdownLabel('2026-03-14T13:00:00Z', now, NY), 'In 4 days');
});

test('the same instant can fall on different days in different zones', () => {
  const now = new Date('2026-03-10T02:00:00Z'); // still March 9 in New York, already March 10 in Tokyo
  const when = '2026-03-10T14:00:00Z';
  assert.equal(daysUntil(when, now, NY), 1);
  assert.equal(daysUntil(when, now, 'Asia/Tokyo'), 0);
});

test('past, distant, missing, invalid and unknown-zone dates give no chip', () => {
  const now = new Date('2026-03-10T15:00:00Z');
  assert.equal(countdownLabel('2026-03-09T15:00:00Z', now, NY), null);
  assert.equal(countdownLabel('2026-09-09T15:00:00Z', now, NY), null);
  assert.equal(countdownLabel(null, now, NY), null);
  assert.equal(countdownLabel('soon', now, NY), null);
  assert.equal(countdownLabel('2026-03-11T13:00:00Z', now, 'Not/AZone'), null);
});

test('a date-only event counts to its own calendar date, not to midnight New York in another zone', () => {
  const now = new Date('2026-12-08T18:00:00Z'); // 10:00 in Los Angeles
  const when = '2026-12-09T05:00:00+00:00'; // FOMC date 2026-12-09, stored as midnight New York
  assert.equal(countdownLabel(when, now, 'America/Los_Angeles'), 'Today'); // the instant alone is wrong for date-only events
  assert.equal(countdownLabel(when, now, 'America/Los_Angeles', '2026-12-09'), 'Tomorrow');
  assert.equal(daysUntil(when, now, 'Asia/Tokyo', '2026-12-09'), 0);
  assert.equal(daysUntil(when, now, NY, 'not a date'), daysUntil(when, now, NY)); // a bad key falls back to the instant
});
