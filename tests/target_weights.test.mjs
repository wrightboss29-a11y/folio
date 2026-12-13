import test from 'node:test';
import assert from 'node:assert/strict';
import { targetView } from '../src/targetWeightsLogic.ts';

test('rows show distance in points, over/under wording, and unassigned remainder', () => {
  const v = targetView({ targets_total: 85, targets: [{ symbol: 'AAA', target_pct: 50 }, { symbol: 'BBB', target_pct: 35 }], price_dates: ['2026-03-02'], note: 'n',
    rows: [{ symbol: 'AAA', weight_pct: 60, target_pct: 50, drift_pts: 10, held: true }, { symbol: 'BBB', weight_pct: 30, target_pct: 35, drift_pts: -5, held: true }, { symbol: 'CCC', weight_pct: 10, target_pct: null, drift_pts: null, held: true }] });
  assert.deepEqual(v.rows.map(r => [r.drift, r.tone]), [['+10.0 pts', 'over'], ['-5.0 pts', 'under'], ['—', 'none']]);
  assert.equal(v.rows[2].target, 'No target');
  assert.equal(v.unassigned, '15.0%');
  assert.equal(v.dates, 'Closes of 2026-03-02');
});

test('reasons have words and bad shape is null', () => {
  assert.match(targetView({ rows: [], targets: [], targets_total: 0, reason: 'no_targets' }).reason, /Set a target/);
  assert.equal(targetView({ rows: 1 }), null);
  assert.match(targetView({ rows: [], targets: [], targets_total: 0, price_dates: ['a', 'b'] }).dates, /different dates/);
});
