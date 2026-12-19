import test from 'node:test';
import assert from 'node:assert/strict';
import { ageText, cooldownRows, digestView, freshnessRows, kindLabel, thresholdText } from '../src/alertsHealthLogic.ts';

test('digest: newest day first, kinds by count, null for bad answers', () => {
  const v = digestView({ days: [
    { date: '2026-12-02', total: 3, unread: 1, kinds: { filing: 1, price_above: 2 } },
    { date: '2026-12-03', total: 0, unread: 0, kinds: {} },
  ] });
  assert.deepEqual(v.map(d => d.date), ['2026-12-03', '2026-12-02']);
  assert.deepEqual(v[1].kinds.map(k => [k.label, k.count]), [['Price above', 2], ['SEC filing', 1]]);
  assert.equal(digestView(null), null);
  assert.equal(digestView({}), null);
  assert.equal(kindLabel('other'), 'other');
});

test('cooldowns: every kind listed, saved hours applied, unknown saved kinds kept', () => {
  const rows = cooldownRows({ cooldowns: [{ kind: 'filing', hours: 6 }, { kind: 'mystery', hours: 2 }] });
  assert.equal(rows.find(r => r.kind === 'filing').hours, 6);
  assert.equal(rows.find(r => r.kind === 'volume').hours, 0);
  assert.equal(rows.at(-1).kind, 'mystery');
  assert.equal(cooldownRows(null), null);
});

test('freshness: ages from the service, unknown when missing', () => {
  assert.equal(ageText(null), 'unknown');
  assert.equal(ageText(7200), '2 hours ago');
  assert.equal(ageText(30), 'moments ago');
  const r = freshnessRows({ watched: 2, server_time: '2026-12-03T15:00:00+00:00', newest_intraday_bar: '2026-12-03T14:00:00+00:00',
    daily: { newest_bar: null, without_bars: ['A'], older_than_5_days: [] }, live: { quotes: 0, newest_quote_age_seconds: null } });
  assert.deepEqual(r.map(x => x.age), ['unknown', '1 hour ago', 'unknown']);
  assert.equal(r[0].detail, 'No saved live prices');
  assert.equal(freshnessRows(null), null);
  assert.equal(freshnessRows({ newest_intraday_bar: null, server_time: '2026-12-03T15:00:00Z' })[1].age, 'unknown');
});
test('rule thresholds read in their unit with a real minus sign', () => {
  assert.deepEqual([thresholdText('drawdown', -10), thresholdText('price_above', 100), thresholdText('daily_move', 5), thresholdText('volume', 2), thresholdText('rsi_below', 30)],
    ['−10%', '$100', '5%', '2×', '30']);
});
