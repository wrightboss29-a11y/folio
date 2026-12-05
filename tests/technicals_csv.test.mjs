import test from 'node:test';
import assert from 'node:assert/strict';
import { technicalsCsv } from '../src/watchlistUtils.ts';

test('technicals CSV: one row per company, missing readings stay empty, text cells are formula-safe', () => {
  const csv = technicalsCsv([
    { symbol: 'AAA', name: '=HYPERLINK("x")', indicators: { rsi14: 55.5, adx14: null, drawdown20: -3.25 } },
    { symbol: 'BBB', name: 'Beta', indicators: {} },
  ]);
  const lines = csv.replace('﻿', '').trimEnd().split('\r\n');
  const header = lines[0].split(',');
  assert.equal(lines.length, 3);
  assert.equal(header[0], '"Symbol"');
  const at = label => header.indexOf(`"${label}"`);
  const aaa = lines[1].split(',');
  assert.equal(aaa[1], '"\'=HYPERLINK(""x"")"');
  assert.equal(aaa[at('RSI 14')], '"55.5"');
  assert.equal(aaa[at('ADX 14')], '');
  assert.equal(aaa[at('20-session drawdown %')], '"-3.25"');
  assert.ok(lines[2].split(',').slice(2).every(c => c === ''));
});
test('technicals CSV: column titles are not formula-guarded, company names still are', () => {
  const csv = technicalsCsv([{ symbol: 'AAA', name: '-Dash Corp', indicators: {} }]);
  const [header, row] = csv.replace('﻿', '').trimEnd().split('\r\n');
  assert.ok(header.includes('"+DI 14"') && header.includes('"-DI 14"'));
  assert.ok(!header.includes("'"));
  assert.ok(row.includes(`"'-Dash Corp"`));
});
