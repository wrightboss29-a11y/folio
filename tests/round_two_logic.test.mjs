import test from 'node:test';
import assert from 'node:assert/strict';
import { moversView, weekView, diagnosticsText, backupCheckText } from '../src/roundTwoLogic.ts';

test('movers rows, missing values and unpriced note', () => {
  const v = moversView({ window: '5d', gainers: [{ symbol: 'AAA', name: 'Alpha', change_pct: 3.456, last: 12.5 }, { symbol: 'BBB', name: null, change_pct: null, last: null }], losers: [{ symbol: 'CCC', name: 'Gamma', change_pct: -1.2, last: 100 }], unpriced: 2 });
  assert.equal(v.gainers[0].percent, '+3.46%');
  assert.equal(v.gainers[0].last, '$12.50');
  assert.equal(v.gainers[1].percent, '—');
  assert.equal(v.gainers[1].last, '—');
  assert.equal(v.losers[0].percent, '-1.20%');
  assert.equal(v.note, '2 tickers have no data for this window');
  assert.equal(moversView({ gainers: [], losers: [], unpriced: 1 }).note, '1 ticker has no data for this window');
  assert.equal(moversView({ gainers: [], losers: [] }).note, '');
  const five = [1, 2, 3, 4, 5].map(n => ({ symbol: 'T' + n, name: null, change_pct: n, last: 1 }));
  assert.equal(moversView({ gainers: five, losers: [], gainers_total: 8, losers_total: 0 }).note, 'showing the biggest 5 of 8 gainers');
  assert.equal(moversView({ gainers: five, losers: [], gainers_total: 5 }).note, ''); // nothing was cut
  assert.equal(moversView(null), null);
  assert.equal(moversView({}), null);
});

test('week ahead keeps empty days and counts events', () => {
  const v = weekView({ days: [{ date: '2026-12-07', weekday: 'Mon', events: [{ symbol: 'AAA', title: 'Earnings', kind: 'earnings_date' }] }, { date: '2026-12-08', weekday: 'Tue', events: [] }, { date: 'bad' }], total: 1 });
  assert.equal(v.total, 1);
  assert.equal(v.days[0].label, 'Dec 7');
  assert.equal(v.days[0].events[0].kind, 'earnings date');
  assert.equal(v.days[1].events.length, 0);
  assert.equal(v.days[2].label, 'bad');
  assert.equal(weekView({ days: [{ date: '2026-12-07', events: [{ title: 'x' }] }] }).total, 1);
  assert.equal(weekView({ days: [{ date: '2026-12-07', events: [{ title: 'x' }] }] }).days[0].events[0].symbol, '—');
  assert.equal(weekView(null), null);
});

test('diagnostics text and backup check text', () => {
  assert.equal(diagnosticsText({ a: 1 }), '{\n  "a": 1\n}');
  assert.equal(diagnosticsText(null), null);
  assert.equal(diagnosticsText([1]), null);
  assert.equal(backupCheckText({ ok: true, instruments: 1 }), 'OK · 1 instrument');
  assert.equal(backupCheckText({ ok: false, instruments: 0, message: 'corrupt' }), 'Not OK · 0 instruments · corrupt');
  assert.equal(backupCheckText({ ok: true }), 'OK · — instruments');
  assert.equal(backupCheckText(null), 'Check unavailable right now.');
  assert.equal(backupCheckText({}), 'Check unavailable right now.');
});
