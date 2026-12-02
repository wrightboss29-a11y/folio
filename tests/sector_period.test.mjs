import test from 'node:test';
import assert from 'node:assert/strict';
import { buildSectorRows } from '../src/sectorBreakdown.ts';
import { fiveSessionRows } from '../src/sectorPeriod.ts';

// Test-only stand-ins for saved API fields, not market data.
const fund = (symbol, ret5, date = '2026-12-01', extra = {}) => ({
  symbol, name: `${symbol} fund`, groups: [], status: 'watching', verified: true, cik: null, position: null, metrics: null, market_quote: null,
  quote: { date, close: 50, volume: 1, source: 'daily', updated_at: date }, daily_quote: { date, close: 50, volume: 1, source: 'daily', updated_at: date },
  daily_indicators: { daily_pct: 0.1, return5_pct: ret5 }, indicators: { daily_pct: 0.1, return5_pct: ret5 }, ...extra,
});

test('5-session rows use the saved return only; gaps stay explicit', () => {
  const instruments = [fund('XLK', 2.5), fund('XLE', null), fund('XLF', -1.25, '2026-11-28'), fund('XLV', 1, '2026-12-01', { status: 'archived' })];
  const rows = fiveSessionRows(buildSectorRows(instruments), instruments);
  const by = Object.fromEntries(rows.map(row => [row.symbol, row]));
  assert.equal(by.XLK.state, 'priced'); assert.equal(by.XLK.changePct, 2.5); assert.equal(by.XLK.basis, 'daily-close');
  assert.equal(by.XLE.state, 'no-price'); assert.equal(by.XLE.changePct, null);
  assert.equal(by.XLV.state, 'no-price'); assert.equal(by.XLV.changePct, null);
  assert.equal(by.XLU.state, 'not-tracked'); assert.equal(by.XLU.changePct, null);
  assert.equal(by.XLF.olderSession, true); assert.equal(by.XLK.olderSession, false);
  assert.equal(rows.length, 11);
});

test('a benchmark-overlaid fund that is not tracked gets no 5-session value', () => {
  const overlaid = buildSectorRows([]).map(row => ({ ...row, state: 'priced', changePct: 9, session: '2026-12-01' }));
  assert.ok(fiveSessionRows(overlaid, []).every(row => row.state === 'not-tracked' && row.changePct === null));
});
