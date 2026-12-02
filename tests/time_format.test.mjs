import test from 'node:test';
import assert from 'node:assert/strict';
import { absoluteTime, describeAge, freshnessOf, parseTime } from '../src/timeFormat.ts';

const NOW = Date.parse('2026-12-02T15:00:00Z');
const ago = ms => new Date(NOW - ms).toISOString();

test('describeAge scales from seconds to days and never invents a time', () => {
  assert.equal(describeAge(ago(10_000), NOW), 'just now');
  assert.equal(describeAge(ago(4 * 60_000), NOW), '4 min ago');
  assert.equal(describeAge(ago(3 * 3_600_000), NOW), '3 h ago');
  assert.equal(describeAge(ago(5 * 86_400_000), NOW), '5 days ago');
  assert.equal(describeAge(null, NOW), null);
  assert.equal(describeAge('not a date', NOW), null);
  assert.equal(describeAge(new Date(NOW + 3_600_000), NOW), 'in the future');
});

test('absoluteTime is explicit about the zone and null for missing input', () => {
  assert.match(absoluteTime('2026-12-02T15:00:00Z', 'America/New_York'), /Dec 2, 2026.*10:00 AM EST/);
  assert.equal(absoluteTime(undefined), null);
  assert.equal(parseTime(''), null);
});

test('freshnessOf buckets by age and treats future or missing stamps as unknown', () => {
  assert.equal(freshnessOf(ago(60_000), NOW, 300_000, 3_600_000), 'fresh');
  assert.equal(freshnessOf(ago(600_000), NOW, 300_000, 3_600_000), 'aging');
  assert.equal(freshnessOf(ago(7_200_000), NOW, 300_000, 3_600_000), 'stale');
  assert.equal(freshnessOf(null, NOW, 300_000, 3_600_000), 'unknown');
  assert.equal(freshnessOf(new Date(NOW + 3_600_000), NOW, 300_000, 3_600_000), 'unknown');
});
