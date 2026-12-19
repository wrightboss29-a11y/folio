import test from 'node:test';
import assert from 'node:assert/strict';
import { formatBytes, serviceDetailRows } from '../src/serviceDetailsLogic.ts';

test('bytes read in units and null is not recorded', () => {
  assert.equal(formatBytes(512), '512 B');
  assert.equal(formatBytes(1536), '1.5 KB');
  assert.equal(formatBytes(52_428_800), '50 MB');
  assert.equal(formatBytes(null), 'not recorded');
  assert.equal(formatBytes(undefined), 'not recorded');
});

test('unrecorded facts are never shown as zero', () => {
  const rows = Object.fromEntries(serviceDetailRows({ database_bytes: null, counts: { alerts: 0, events: null }, last_source_success: null, newest_live_quote: null, newest_daily_bar: '2026-02-27', network: false }));
  assert.equal(rows['Database size'], 'not recorded');
  assert.equal(rows['Alerts saved'], '0');
  assert.equal(rows['Events saved'], 'not recorded');
  assert.equal(rows['Last successful source check'], 'not recorded');
  assert.equal(rows['Newest saved live quote'], 'not recorded');
  assert.equal(rows['Newest daily bar'], '2026-02-27');
  assert.equal(rows['Background collection'], 'Off (no-network mode)');
  assert.equal(rows['Sources by status'], 'not recorded');
});

test('timestamps render in the chosen zone', () => {
  const rows = Object.fromEntries(serviceDetailRows({ last_source_success: '2026-03-02T15:00:00+00:00' }, 'America/New_York'));
  assert.match(rows['Last successful source check'], /Mar 2, 2026/);
  assert.match(rows['Last successful source check'], /10:00/);
});
