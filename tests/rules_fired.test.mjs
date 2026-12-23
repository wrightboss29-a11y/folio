import test from 'node:test';
import assert from 'node:assert/strict';
import { rulesFiredRows, summary } from '../src/rulesFiredLogic.ts';

const rule = (rule_id, count, latest_at = '2026-03-01T02:30:00Z', rule_text = `price above 101 · ${rule_id}`) => ({ rule_id, rule_text, count, latest_at });

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', 5, {}, { rules: 'no' }]) assert.equal(rulesFiredRows(bad, 'UTC'), null);
});
test('keeps server order and shows the date in the given zone', () => {
  const rows = rulesFiredRows({ days: 30, rules: [rule('a', 5), rule('b', 2)] }, 'America/New_York');
  assert.deepEqual(rows.map(r => [r.ruleId, r.count, r.latest]), [['a', 5, 'Feb 28, 2026'], ['b', 2, 'Feb 28, 2026']]);
  assert.equal(rows[0].text, 'price above 101 · a');
  assert.equal(rulesFiredRows({ rules: [rule('a', 1)] }, 'Asia/Tokyo')[0].latest, 'Mar 1, 2026');
});
test('malformed rows are dropped; an unreadable date stays explicit', () => {
  const rows = rulesFiredRows({ rules: [null, rule('', 3), rule('x', 'many'), rule('y', 0), { rule_id: 'z', count: 2 }, rule('ok', 2, 'not a date')] }, 'UTC');
  assert.deepEqual(rows, [{ ruleId: 'ok', text: 'price above 101 · ok', count: 2, latest: null }]);
});
test('summary wording', () => {
  assert.equal(summary({ days: 30, rules: [rule('a', 1), rule('b', 1), rule('c', 1)] }), '3 rules raised alerts in the last 30 days');
  assert.equal(summary({ days: 7, rules: [rule('a', 1)] }), '1 rule raised alerts in the last 7 days');
  assert.equal(summary({ days: 30, rules: [] }), 'No alerts in the last 30 days are linked to a single rule');
  assert.equal(summary({ days: 1, rules: [] }), 'No alerts in the last 1 day are linked to a single rule');
});
