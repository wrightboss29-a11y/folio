import test from 'node:test';
import assert from 'node:assert/strict';
import { dividendView } from '../src/dividendCalendarLogic.ts';

test('upcoming rows show expected cash at today\'s shares; recent rows say whether a cash entry matches', () => {
  const v = dividendView({ upcoming: [{ symbol: 'AAA', ex_date: '2026-04-01', pay_date: '2026-04-20', per_share: 0.25, expected: 10, shares: 40 }],
    recent: [{ symbol: 'AAA', ex_date: '2026-01-01', pay_date: '2026-01-20', per_share: 0.25, recorded: true, recorded_amount: 10 }, { symbol: 'BBB', ex_date: '2026-01-02', per_share: 1, recorded: false }],
    splits: [{ symbol: 'CCC', date: '2026-02-02', from: 1, to: 10, status: 'unadjusted', text: 't' }, { symbol: 'bad' }], note: 'n' });
  assert.equal(v.upcoming[0].amount, 'About $10.00');
  assert.match(v.upcoming[0].note, /\$0\.25 a share × 40 shares/);
  assert.match(v.recent[0].note, /Matches a dividend in your cash record \(\$10\.00\)/);
  assert.match(v.recent[1].note, /No matching dividend/);
  assert.deepEqual(v.splits.map(s => [s.symbol, s.label, s.flagged]), [['CCC', '2026-02-02 · 10-for-1', true]]);
});

test('bad shape is null and an empty reason has words', () => {
  assert.equal(dividendView({ upcoming: 1 }), null);
  assert.match(dividendView({ upcoming: [], recent: [], splits: [], reason: 'no_positions' }).reason, /holding/);
});
