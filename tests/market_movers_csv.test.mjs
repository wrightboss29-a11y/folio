import test from 'node:test';
import assert from 'node:assert/strict';
import { cell, moversCsv } from '../src/marketScreenExport.ts';

// Test-only stand-ins, not market data.
const item = (symbol, name, extra = {}) => ({ symbol, name, quote: null, market_quote: null, indicators: { daily_pct: null }, ...extra });

test('movers CSV lists the panel as shown, leaves missing values empty and defuses formulas', () => {
  const csv = moversCsv([
    item('AAA', 'Alpha, Inc.', { market_quote: { close: 10.5, feed: 'iex', timestamp: '2026-12-02T15:00:00Z' }, indicators: { daily_pct: 1.25 } }),
    item('BBB', '=HYPERLINK("x")'),
  ], 'Daily winners', '2026-12-02', '2026-12-02T16:00:00Z');
  const lines = csv.trim().split('\r\n');
  assert.equal(lines[0], '"Panel","Session","Symbol","Company","Price","Daily change %","Price source","Price observed at","Exported at"');
  assert.equal(lines[1], '"Daily winners","2026-12-02","AAA","Alpha, Inc.",10.5,1.25,"iex","2026-12-02T15:00:00Z","2026-12-02T16:00:00Z"');
  assert.equal(lines[2], '"Daily winners","2026-12-02","BBB","\'=HYPERLINK(""x"")","","","No saved quote","","2026-12-02T16:00:00Z"');
});

test('an empty panel exports only the header', () => {
  assert.equal(moversCsv([], 'Daily losers', null, 'now').trim().split('\r\n').length, 1);
});

test('cell neutralises leading formula characters but keeps numbers numeric', () => {
  assert.equal(cell('=HYPERLINK("x")'), '"\'=HYPERLINK(""x"")"');
  assert.equal(cell('@name'), '"\'@name"');
  assert.equal(cell(-1.5), '-1.5');
});
