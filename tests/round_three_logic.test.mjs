import test from 'node:test';
import assert from 'node:assert/strict';
import { returnsView, compareView, upcomingView, savedSelection, toggleSymbol } from '../src/roundThreeLogic.ts';

test('returns chips: signed percent, dash for null, as-of date', () => {
  const v = returnsView({ symbol: 'AAA', as_of: '2026-12-02', last: 10, returns: { '1w': 1.234, '1m': -2, '3m': null, ytd: 0, '1y': undefined } });
  assert.deepEqual(v.chips.map(c => c.text), ['+1.23%', '-2.00%', '—', '0.00%', '—']);
  assert.deepEqual(v.chips.map(c => c.tone), ['up', 'down', 'none', 'flat', 'none']);
  assert.equal(v.asOf, 'Dec 2, 2026');
  assert.equal(returnsView(null), null);
  assert.equal(returnsView({ symbol: 'AAA' }), null);
});

test('compare: gaps over five days start a new segment, baseline and last values', () => {
  const v = compareView({ days: 90, series: [
    { symbol: 'AAA', points: [{ date: '2026-01-01', value: 100 }, { date: '2026-01-02', value: 110 }, { date: '2026-01-10', value: 120 }, { date: '2026-01-12', value: 90 }] },
    { symbol: 'BBB', points: [{ date: '2026-01-05', value: 100 }, { date: '2026-01-06', value: null }, { date: '2026-01-07', value: 105 }] },
    { symbol: 'CCC', points: [] },
  ] }, 100, 100);
  assert.equal(v.lines[0].segments.length, 2);
  assert.match(v.lines[0].segments[1], /^M/);
  assert.equal(v.lines[1].segments.length, 1); // null dropped, 2-day gap stays joined
  assert.equal(v.lines[0].last, '90.0');
  assert.equal(v.lines[1].index, 1);
  assert.deepEqual(v.empty, ['CCC']);
  assert.equal(v.baseline, '66.7'); // range 90..120, 100 sits a third of the way up
  assert.equal(compareView(null), null);
  assert.deepEqual(compareView({ series: [{ symbol: 'AAA', points: [] }] }).lines, []);
});

test('saved selection and toggling stay within known tickers and five picks', () => {
  assert.deepEqual(savedSelection('["AAA","ZZZ","AAA","BBB"]', ['AAA', 'BBB']), ['AAA', 'BBB']);
  assert.deepEqual(savedSelection('not json', ['AAA']), []);
  assert.deepEqual(savedSelection(null, ['AAA']), []);
  const five = ['A', 'B', 'C', 'D', 'E'];
  assert.deepEqual(toggleSymbol(five, 'F'), five);
  assert.deepEqual(toggleSymbol(five, 'C'), ['A', 'B', 'D', 'E']);
});

test('upcoming items are sorted, malformed rows dropped, gaps shown as dash', () => {
  const v = upcomingView({ days: 30, items: [{ date: '2026-12-10', symbol: 'BBB', title: 'Earnings', kind: 'earnings' }, { date: 'bad' }, { date: '2026-12-05', symbol: null, title: '' }] });
  assert.deepEqual(v.map(i => [i.label, i.symbol, i.title]), [['Dec 5, 2026', '—', '—'], ['Dec 10, 2026', 'BBB', 'Earnings']]);
  assert.equal(upcomingView({}), null);
});
