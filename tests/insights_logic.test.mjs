import test from 'node:test';
import assert from 'node:assert/strict';
import { allocationView, rangeView, alertStripView, breadthLabel, backupRows, unpricedNote, breadthAsOf } from '../src/insightsLogic.ts';

test('allocation rows and unpriced note', () => {
  const v = allocationView({ total_value: 1000, groups: [{ name: 'Tech', value: 750, weight: 0.75, count: 3 }, { name: 'Energy', value: 250, weight: 0.25, count: 1 }], unpriced: ['AAA', 'BBB'], as_of: null });
  assert.equal(v.rows[0].percent, '75.0%');
  assert.equal(v.rows[0].width, 75);
  assert.equal(v.unpricedNote, '2 holdings have no price and are not counted');
  assert.equal(unpricedNote(1), '1 holding has no price and is not counted');
  assert.equal(allocationView({ total_value: 0, groups: [], unpriced: [] }).rows.length, 0);
  assert.equal(allocationView(null), null);
  assert.equal(allocationView({ total_value: 5, groups: [{ name: 'X', value: 5, weight: null, count: 1 }] }).rows[0].percent, '100.0%');
});

test('range view', () => {
  const v = rangeView({ high_52w: 200, low_52w: 100, last: 150, from_high_pct: -25, from_low_pct: 50 });
  assert.equal(v.ready, true);
  assert.equal(v.position, 50);
  assert.equal(v.fromHigh, '-25.0%');
  assert.equal(v.fromLow, '+50.0%');
  assert.equal(rangeView({ high_52w: null, low_52w: null, last: 10 }).message, 'Not enough saved daily bars');
  assert.equal(rangeView({ high_52w: 90, low_52w: 100, last: 95 }).ready, false);
  assert.equal(rangeView(null), null);
  assert.equal(rangeView({ high_52w: 200, low_52w: 100, last: 250 }).position, 100);
});

test('alert strip', () => {
  const v = alertStripView({ days: 30, total: 5, by_kind: { price_move: 3, news_match: 2, zero: 0 }, by_day: [{ date: '2026-01-01', count: 0 }, { date: '2026-01-02', count: 4 }, { date: '2026-01-03', count: 1 }] });
  assert.deepEqual(v.kinds, [{ kind: 'price move', count: 3 }, { kind: 'news match', count: 2 }]);
  assert.equal(v.bars[0].height, 0);
  assert.equal(v.bars[1].height, 100);
  assert.match(v.summary, /5 alerts in the last 30 days; busiest day 2026-01-02 with 4/);
  assert.equal(alertStripView({ days: 30, total: 0, by_day: [] }).summary, '0 alerts in the last 30 days.');
  assert.equal(alertStripView(null), null);
  assert.equal(alertStripView({}), null);
});

test('breadth label', () => {
  assert.equal(breadthLabel({ up: 5, down: 3, flat: 1, unpriced: 0 }), 'Up 5 · Down 3 · Flat 1');
  assert.equal(breadthLabel({ up: 5, down: 3, flat: 1, unpriced: 2 }), 'Up 5 · Down 3 · Flat 1 · 2 unpriced');
  assert.equal(breadthLabel({ up: null, down: 3, flat: 1 }), null);
  assert.equal(breadthLabel(null), null);
});

test('backup rows', () => {
  const rows = backupRows([{ name: 'folio-2026-01-02.sqlite3', bytes: 2048, created: '2026-01-02T15:30:00Z' }, { name: 'bad', bytes: NaN, created: 'nope' }], 'UTC');
  assert.equal(rows[0].size, '2.0 KB');
  assert.match(rows[0].date, /Jan 2, 2026/);
  assert.equal(rows[1].size, '—');
  assert.equal(rows[1].date, '—');
  assert.equal(backupRows(undefined), null);
  assert.deepEqual(backupRows([]), []);
});

test('allocation names unpriced holdings and range states its basis', () => {
  const a = allocationView({ total_value: 10, groups: [{ name: 'X', value: 10, weight: 1, count: 1 }], unpriced: ['ABC', 'XYZ'], as_of: '2026-12-02' });
  assert.equal(a.unpricedNames, 'ABC, XYZ');
  assert.match(a.asOf, /Dec 2, 2026/);
  assert.equal(allocationView({ total_value: 10, groups: [] }).asOf, '');
  const r = rangeView({ high_52w: 200, low_52w: 100, last: 150, bars: 25, as_of: '2026-12-03' });
  assert.equal(r.basis, 'Based on 25 saved daily bars · as of Dec 3, 2026');
  assert.equal(rangeView({ high_52w: 200, low_52w: 100, last: 150 }).basis, 'Based on saved daily bars');
});

test('backup times use the settings zone and survive an unknown one', () => {
  const list = [{ name: 'a', bytes: 10, created: '2026-12-03T03:30:00Z' }];
  assert.match(backupRows(list, 'America/New_York')[0].date, /Dec 2, 2026/);
  assert.match(backupRows(list, 'Not/AZone')[0].date, /2026/);
});

test('breadth chip date', () => {
  assert.match(breadthAsOf({ up: 1, down: 1, flat: 0, as_of: '2026-12-03' }), /Dec 3, 2026/);
  assert.equal(breadthAsOf({ up: 1 }), '');
  assert.equal(breadthAsOf(null), '');
});
test('alert kind chips use the same names as the rule list', () => {
  assert.deepEqual(alertStripView({ days: 30, total: 2, by_kind: { rsi_below: 1, price_above: 1 }, by_day: [] }).kinds.map(k => k.kind), ['Price above', 'RSI below']);
});
