import test from 'node:test';
import assert from 'node:assert/strict';
import { gapLabel, lastSeenLabel, normalizeQuiet } from '../src/coverageGapsLogic.ts';

test('normalizeQuiet rejects unexpected shapes and keeps the service order', () => {
  assert.equal(normalizeQuiet(null), null);
  assert.equal(normalizeQuiet({ error: 'Not found' }), null);
  const data = normalizeQuiet({ days: 14, companies: [
    { symbol: 'AAA', name: 'A Inc', last_at: null, days_since: null },
    { symbol: 'BBB', name: 'B Inc', last_at: '2026-06-10T08:00:00+00:00', days_since: 20 },
    { name: 'no symbol' },
  ] });
  assert.deepEqual(data.companies.map(c => c.symbol), ['AAA', 'BBB']);
});

test('labels are neutral and distinguish none saved from stale', () => {
  const none = { symbol: 'AAA', name: 'A', last_at: null, days_since: null };
  const stale = { symbol: 'BBB', name: 'B', last_at: '2026-06-10T08:00:00+00:00', days_since: 20 };
  assert.equal(gapLabel(none, 14), 'None saved');
  assert.equal(gapLabel(stale, 14), 'No saved news or filings in 14 days');
  assert.equal(lastSeenLabel(none), 'No saved news or filings');
  assert.equal(lastSeenLabel(stale, 'America/New_York'), 'Newest saved item 20 days ago (Jun 10, 2026)');
});
