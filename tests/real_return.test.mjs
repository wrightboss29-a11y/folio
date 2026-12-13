import test from 'node:test';
import assert from 'node:assert/strict';
import { realReturnView } from '../src/realReturnLogic.ts';

test('shows both returns beside SPY with the flows and any skipped dates named', () => {
  const v = realReturnView({ start: '2026-01-02', end: '2026-01-06', twr_pct: 15.5, mwr_pct: 17.25, spy_pct: 2, skipped_dates: 1, deposits: 2100, withdrawals: 0, note: 'n' });
  assert.deepEqual(v.stats.map(s => s.value), ['+15.5%', '+17.3%', '+2.0%']);
  assert.match(v.period, /1 date skipped/);
  assert.match(v.stats[1].sub, /\$2,100 added/);
});

test('a reason replaces the numbers, and a bad shape is null', () => {
  const v = realReturnView({ twr_pct: null, reason: 'trade_without_cash' });
  assert.deepEqual(v.stats, []);
  assert.match(v.reason, /matching cash entry/);
  assert.equal(realReturnView({}), null);
  assert.equal(realReturnView({ twr_pct: null, start: null }), null);
});
