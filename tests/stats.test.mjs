import test from 'node:test';
import assert from 'node:assert/strict';
import { alertStats } from '../src/statsLogic.ts';

const at = (created_at, extra = {}) => ({ symbol: 'AAA', kind: 'price_move', created_at, read_at: null, ...extra });

test('alerts are counted by day in the chosen time zone, only inside the window', () => {
  const s = alertStats([at('2026-03-10T03:00:00Z'), at('2026-03-09T15:00:00Z', { read_at: 'x', symbol: 'BBB' }), at('2025-01-01T00:00:00Z'), at('not a date')],
    new Date('2026-03-10T15:00:00Z'), 'America/New_York');
  assert.equal(s.total, 2);
  assert.equal(s.unread, 1);
  assert.equal(s.days.length, 30);
  assert.equal(s.days.at(-1).label, '2026-03-10');
  assert.equal(s.days.at(-2).count, 2);  // 03:00 UTC is still 9 March in New York
  assert.deepEqual(s.kinds, [{ label: 'price_move', count: 2 }]);
  assert.equal(s.partial, false);
});

test('a full 500-alert list inside the window is marked partial', () => {
  const many = Array.from({ length: 500 }, () => at('2026-03-09T15:00:00Z'));
  many[499] = at('not a date');
  assert.equal(alertStats(many, new Date('2026-03-10T15:00:00Z'), 'America/New_York').partial, true);
});
