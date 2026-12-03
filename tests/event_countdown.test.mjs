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
