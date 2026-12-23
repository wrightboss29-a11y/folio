import test from 'node:test';
import assert from 'node:assert/strict';
import { groupsView } from '../src/roundFourLogic.ts';

test('groups today: sorted by average, nulls last, dash for missing', () => {
  const v = groupsView({ as_of: '2026-12-03', groups: [
    { name: 'Empty', count: 2, priced: 0, avg_change_pct: null, best: null, worst: null },
    { name: 'Down', count: 3, priced: 3, avg_change_pct: -1.5, best: { symbol: 'AAA', change_pct: 0.5 }, worst: { symbol: 'BBB', change_pct: -3 } },
    { name: 'Up', count: 1, priced: 1, avg_change_pct: 2, best: { symbol: 'CCC', change_pct: 2 }, worst: { symbol: 'CCC', change_pct: 2 } },
    { name: 'Also empty', count: 1 },
  ] });
  assert.deepEqual(v.map(r => r.name), ['Up', 'Down', 'Also empty', 'Empty']);
  assert.deepEqual(v.map(r => r.text), ['+2.00%', '-1.50%', '—', '—']);
  assert.equal(v[1].priced, '3 of 3 priced');
  assert.equal(v[2].priced, '0 of 1 priced');
  assert.deepEqual(v[1].worst, { symbol: 'BBB', text: '-3.00%', tone: 'down' });
  assert.equal(v[3].best, null);
  assert.equal(groupsView(null), null);
  assert.equal(groupsView({}), null);
});

test('private notes markdown lists newest first and has an empty state', async () => {
  const { privateNotesMarkdown } = await import('../src/roundFourLogic.ts');
  assert.match(privateNotesMarkdown({}), /No private notes on this device/);
  const md = privateNotesMarkdown({ AAA: { text: 'old', updated: '2026-01-01' }, BBB: { text: ' new ', updated: '2026-02-01' } });
  assert.ok(md.indexOf('## BBB') < md.indexOf('## AAA'));
  assert.match(md, /\n> new\n/);
  assert.match(privateNotesMarkdown({ CCC: { text: '# Fake\n## ZZZ', updated: '2026-03-01' } }), /\n> ## ZZZ\n/);
});
