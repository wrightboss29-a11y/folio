import test from 'node:test';
import assert from 'node:assert/strict';
import { summarizeSinceVisit, gapLabel, readLastVisit, writeLastVisit, MIN_GAP_MS } from '../src/sinceLastVisitLogic.ts';

const now = Date.parse('2026-03-10T12:00:00Z');
const last = now - 5 * 3_600_000;
const iso = ms => new Date(ms).toISOString();

test('counts alerts and undated stories that arrived after the last visit', () => {
  const alerts = [{ created_at: iso(now - 3_600_000), read_at: null }, { created_at: iso(now - 7_200_000), read_at: '2026-03-10T11:00:00Z' }, { created_at: iso(last - 1000), read_at: null }];
  const events = [{ published_at: iso(now - 1000), occurs_at: null }, { published_at: iso(now - 1000), occurs_at: '2026-03-12T14:00:00Z' }, { published_at: iso(last - 5), occurs_at: null }];
  assert.deepEqual(summarizeSinceVisit(last, now, alerts, events), { sinceMs: 5 * 3_600_000, newAlerts: 2, unreadAlerts: 1, newStories: 1 });
});

test('no summary for a first visit, a short gap, or nothing new', () => {
  const alerts = [{ created_at: iso(now - 1000), read_at: null }];
  assert.equal(summarizeSinceVisit(null, now, alerts, []), null);
  assert.equal(summarizeSinceVisit(now - MIN_GAP_MS + 1000, now, alerts, []), null);
  assert.equal(summarizeSinceVisit(last, now, [{ created_at: iso(last - 1), read_at: null }], []), null);
  assert.equal(summarizeSinceVisit(last, now, [{ created_at: 'not a date', read_at: null }], []), null);
});

test('storage helpers and gap wording', () => {
  const data = {};
  const store = { getItem: k => data[k] ?? null, setItem: (k, v) => { data[k] = v; } };
  assert.equal(readLastVisit(store), null);
  writeLastVisit(store, 1234567);
  assert.equal(readLastVisit(store), 1234567);
  assert.equal(readLastVisit({ getItem: () => 'junk' }), null);
  assert.equal(gapLabel(10 * 60_000), 'less than an hour ago');
  assert.equal(gapLabel(5 * 3_600_000), 'about 5 hours ago');
  assert.equal(gapLabel(72 * 3_600_000), 'about 3 days ago');
});
