import test from 'node:test';
import assert from 'node:assert/strict';
import { b5Csv, cellText, filterRows, readB5Prefs, saveB5Prefs, sortRows, tone, DEFAULT_B5_PREFS } from '../src/b5-market.ts';

// Hand-built TEST rows, not market data.
const row = (symbol, rs63, extra = {}) => ({ symbol, name: symbol + ' Inc', date: '2026-03-09', close: 10, rs21: null, rs63, vs_sma20: null, vs_sma50: null, vs_sma200: null,
  range_pos: null, from_high: null, from_low: null, atr_pct: null, corr60: null, beta60: null, corr_obs: 0, up_days: null, close_location: null, day_type: null, monthly: {}, ...extra });

test('missing values sort last in both directions, ties by symbol', () => {
  const rows = [row('C', null), row('B', 2), row('A', 2), row('D', -1), row('E', null)];
  assert.deepEqual(sortRows(rows, 'rs63', 'desc').map(r => r.symbol), ['A', 'B', 'D', 'C', 'E']);
  assert.deepEqual(sortRows(rows, 'rs63', 'asc').map(r => r.symbol), ['D', 'A', 'B', 'C', 'E']);
  assert.deepEqual(sortRows(rows, 'symbol', 'desc').map(r => r.symbol), ['E', 'D', 'C', 'B', 'A']);
});

test('cells show a dash for missing or non-finite values, never NaN', () => {
  const r = row('A', NaN, { up_days: 12, corr60: 0.456, range_pos: 99.6 });
  assert.equal(cellText(r, 'rs63'), '—');
  assert.equal(cellText(r, 'rs21'), '—');
  assert.equal(cellText(r, 'up_days'), '12 of 20');
  assert.equal(cellText(r, 'corr60'), '0.46');
  assert.equal(cellText(r, 'range_pos'), '100%');
  assert.equal(cellText(row('B', 1.25), 'rs63'), '+1.3 pp');
  assert.equal(tone(null), 'b5-none');
  assert.equal(tone(-5), 'b5-down3');
});

test('filter, prefs and CSV', () => {
  assert.deepEqual(filterRows([row('NVDA', 1), row('AAPL', 1)], ' nv ').map(r => r.symbol), ['NVDA']);
  const store = new Map();
  const storage = { getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) };
  assert.deepEqual(readB5Prefs(storage), DEFAULT_B5_PREFS);
  assert.equal(saveB5Prefs({ sort: 'atr_pct', dir: 'asc', query: 'x' }, storage), true);
  assert.deepEqual(readB5Prefs(storage), { sort: 'atr_pct', dir: 'asc', query: 'x' });
  store.set('folio-b5-market-v1', '{"sort":"bogus","dir":7}');
  assert.deepEqual(readB5Prefs(storage), DEFAULT_B5_PREFS);
  store.set('folio-b5-market-v1', 'not json');
  assert.deepEqual(readB5Prefs(storage), DEFAULT_B5_PREFS);
  const csv = b5Csv([row('=X', null, { rs21: 1.5 })], '2026-03-09');
  assert.match(csv, /^"Symbol"/);
  assert.match(csv, /"'=X"/);  // spreadsheet formula text is neutralised
  assert.match(csv, /,1\.5,/);
  assert.match(csv, /"=X Inc"|"'=X Inc"/);
});
