import { test } from 'node:test';
import assert from 'node:assert/strict';
import { isDateOnly, newestFirst, savedDateLabel } from '../src/newsDates.ts';
import { policyDate } from '../src/geopoliticsUtils.ts';

test('a bare saved date keeps its own calendar day and shows no invented time', () => {
  assert.equal(savedDateLabel('2026-06-01', 'America/New_York'), 'Jun 1, 2026 · date only');
  assert.equal(savedDateLabel('2026-06-01', 'Asia/Tokyo'), 'Jun 1, 2026 · date only');
  assert.match(savedDateLabel('2026-06-01T03:00:00Z', 'America/New_York'), /May 31, 2026/);
  assert.equal(savedDateLabel('nope'), 'Date unavailable');
  assert.equal(savedDateLabel(''), 'Date unavailable');
  assert.ok(isDateOnly(' 2026-06-01 ') && !isDateOnly('2026-06-01T00:00:00Z'));
});

test('newest first compares instants, not strings with different offsets', () => {
  const items = ['2026-06-01T23:00:00-04:00', '2026-06-02T01:00:00Z', 'bad'];
  assert.deepEqual([...items].sort(newestFirst), ['2026-06-01T23:00:00-04:00', '2026-06-02T01:00:00Z', 'bad']);
});

test('geopolitics treats a bare date as date-only even without a precision flag', () => {
  assert.equal(policyDate('2026-12-07', undefined, 'America/New_York'), 'Dec 7, 2026 · date only');
});

test('a missing alert time reads as unavailable, not as 1970', () => {
  assert.equal(savedDateLabel(null, 'America/New_York'), 'Date unavailable');
  assert.equal(savedDateLabel(undefined), 'Date unavailable');
});
