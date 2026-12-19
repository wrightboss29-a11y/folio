import test from 'node:test';
import assert from 'node:assert/strict';
import {
  SECTOR_ETFS, buildSectorRows, sortSectorRows, filterSectorRows, symmetricExtent, barGeometry,
  summarizeSectors, formatChange, describeSectorRow, sectorBreakdownCsv, roundedChange,
} from '../src/sectorBreakdown.ts';

// These fixtures are test-only stand-ins for saved API fields. They are not market data.
const TZ = 'America/New_York';
const NOW = Date.parse('2026-12-02T16:30:00Z');
const live = (symbol, close, previous_close, extra = {}) => ({
  symbol, name: `${symbol} fund`, groups: [], status: 'watching', verified: true, cik: null, quote: null, position: null, metrics: null, indicators: {},
  market_quote: { close, previous_close, open: null, high: null, low: null, volume: null, timestamp: '2026-12-02T16:25:00Z', feed: 'iex', updated_at: '2026-12-02T16:25:05Z' },
  ...extra,
});
const dailyOnly = (symbol, date, close, pct) => ({
  symbol, name: `${symbol} fund`, groups: [], status: 'watching', verified: true, cik: null, position: null, metrics: null,
  market_quote: null, quote: { date, close, volume: 1, source: 'daily', updated_at: date }, daily_quote: { date, close, volume: 1, source: 'daily', updated_at: date },
  daily_indicators: { daily_pct: pct }, indicators: { daily_pct: pct },
});

test('lists exactly the eleven SPDR sector funds in a stable order', () => {
  assert.deepEqual(SECTOR_ETFS.map(item => item.symbol), ['XLK', 'XLC', 'XLY', 'XLF', 'XLV', 'XLI', 'XLE', 'XLP', 'XLU', 'XLB', 'XLRE']);
  const rows = buildSectorRows([], TZ, NOW);
  assert.equal(rows.length, 11);
  assert.ok(rows.every(row => row.state === 'not-tracked' && row.changePct === null && row.reason));
});

test('change comes from the saved quote and previous close, never from a guess', () => {
  const rows = buildSectorRows([live('XLK', 102, 100), live('XLE', 98, 100)], TZ, NOW, 'iex');
  const xlk = rows.find(row => row.symbol === 'XLK');
  assert.equal(xlk.state, 'priced');
  assert.ok(Math.abs(xlk.changePct - 2) < 1e-9);
  assert.equal(xlk.basis, 'snapshot');
  assert.equal(xlk.fresh, true);
  assert.equal(xlk.session, '2026-12-02');
  assert.ok(Math.abs(rows.find(row => row.symbol === 'XLE').changePct + 2) < 1e-9);
});

test('a tracked fund without a usable price gets an explicit no-price row, not a zero', () => {
  const noQuote = { ...live('XLF', 1, 1), market_quote: null, quote: null, daily_quote: null, daily_indicators: {}, indicators: {} };
  const noPrevious = live('XLV', 100, null);
  const oneClose = { ...dailyOnly('XLI', '2026-12-01', 50, null) };
  const rows = buildSectorRows([noQuote, noPrevious, oneClose], TZ, NOW);
  for (const symbol of ['XLF', 'XLV', 'XLI']) {
    const row = rows.find(item => item.symbol === symbol);
    assert.equal(row.state, 'no-price', symbol);
    assert.equal(row.changePct, null);
    assert.equal(barGeometry(row.changePct, 2), null);
    assert.ok(row.reason.length > 10);
  }
  assert.match(rows.find(row => row.symbol === 'XLV').reason, /previous close/);
});

test('unconfirmed or inactive saved funds are not-tracked with a reason', () => {
  const rows = buildSectorRows([{ ...live('XLB', 100, 99), verified: false }, { ...live('XLP', 100, 99), status: 'sold' }], TZ, NOW);
  assert.equal(rows.find(row => row.symbol === 'XLB').state, 'not-tracked');
  assert.match(rows.find(row => row.symbol === 'XLB').reason, /not confirmed/);
  assert.equal(rows.find(row => row.symbol === 'XLP').state, 'not-tracked');
  assert.match(rows.find(row => row.symbol === 'XLP').reason, /sold/);
});

test('daily-close fallback is used when no quote exists and flagged as an earlier session when older', () => {
  const rows = buildSectorRows([live('XLK', 101, 100), dailyOnly('XLU', '2026-11-30', 70, -0.5)], TZ, NOW);
  const xlu = rows.find(row => row.symbol === 'XLU');
  assert.equal(xlu.state, 'priced');
  assert.equal(xlu.basis, 'daily-close');
  assert.equal(xlu.changePct, -0.5);
  assert.equal(xlu.olderSession, true);
  assert.equal(rows.find(row => row.symbol === 'XLK').olderSession, false);
});

test('a snapshot outside the freshness window or on another feed is marked not fresh', () => {
  const old = live('XLK', 101, 100);
  old.market_quote.timestamp = '2026-12-02T14:00:00Z';
  assert.equal(buildSectorRows([old], TZ, NOW, 'iex')[0].fresh, false);
  assert.equal(buildSectorRows([live('XLK', 101, 100)], TZ, NOW, 'sip')[0].fresh, false);
});

test('sorting keeps priced rows first and the gaps last, in every mode', () => {
  const rows = buildSectorRows([live('XLK', 103, 100), live('XLE', 97, 100), live('XLU', 100, 100), { ...live('XLF', 1, 1), market_quote: null, quote: null, daily_quote: null }, dailyOnly('XLV', '2026-11-30', 10, 5)], TZ, NOW);
  const strongest = sortSectorRows(rows, 'strongest').map(row => row.symbol);
  assert.deepEqual(strongest.slice(0, 3), ['XLK', 'XLU', 'XLE']);
  assert.equal(strongest[3], 'XLV');
  assert.equal(strongest[4], 'XLF');
  assert.ok(rows.filter(row => row.state === 'not-tracked').every(row => strongest.indexOf(row.symbol) > 4));
  assert.deepEqual(sortSectorRows(rows, 'weakest').slice(0, 3).map(row => row.symbol), ['XLE', 'XLU', 'XLK']);
  assert.deepEqual(sortSectorRows(rows, 'ticker').slice(0, 3).map(row => row.symbol), ['XLE', 'XLK', 'XLU']);
  assert.deepEqual(sortSectorRows(rows, 'sector').slice(0, 3).map(row => row.sector), ['Energy', 'Technology', 'Utilities']);
  assert.equal(sortSectorRows(rows, 'strongest').length, rows.length);
});

test('filters never turn a missing price into a value', () => {
  const rows = buildSectorRows([live('XLK', 103, 100), live('XLE', 97, 100), live('XLU', 100, 100)], TZ, NOW);
  assert.deepEqual(filterSectorRows(rows, 'advancing').map(row => row.symbol), ['XLK']);
  assert.deepEqual(filterSectorRows(rows, 'declining').map(row => row.symbol), ['XLE']);
  assert.equal(filterSectorRows(rows, 'with-data').length, 3);
  assert.equal(filterSectorRows(rows, 'missing').length, 8);
  assert.equal(filterSectorRows(rows, 'all').length, 11);
});

test('bars use one symmetric scale around zero', () => {
  const rows = buildSectorRows([live('XLK', 103.2, 100), live('XLE', 98.6, 100)], TZ, NOW);
  const extent = symmetricExtent(rows);
  assert.equal(extent, 5);
  const gain = barGeometry(3.2, extent), loss = barGeometry(-1.4, extent);
  assert.equal(gain.side, 'gain');
  assert.equal(loss.side, 'loss');
  assert.ok(Math.abs(gain.widthPct - 64) < 1e-9);
  assert.ok(Math.abs(loss.widthPct - 28) < 1e-9);
  // Same distance from zero draws the same width on either side.
  assert.equal(barGeometry(2, extent).widthPct, barGeometry(-2, extent).widthPct);
  assert.equal(symmetricExtent([]), 1);
  assert.equal(symmetricExtent(buildSectorRows([live('XLK', 100, 100)], TZ, NOW)), 1);
  assert.equal(barGeometry(4.9999, 5).widthPct <= 100, true);
  assert.equal(barGeometry(9, 5).widthPct, 100);
});

test('a real zero change is a flat tick, and a tiny move that rounds to zero is not a gain or loss', () => {
  assert.deepEqual(barGeometry(0, 2), { side: 'flat', widthPct: 0 });
  assert.deepEqual(barGeometry(-0.003, 2), { side: 'flat', widthPct: 0 });
  assert.equal(formatChange(-0.003), '0.00%');
  assert.equal(formatChange(1.234), '+1.23%');
  assert.equal(formatChange(-1.236), '-1.24%');
  assert.equal(formatChange(null), '—');
  assert.equal(roundedChange(Number.NaN), null);
  assert.equal(barGeometry(null, 2), null);
  assert.equal(barGeometry(Number.NaN, 2), null);
});

test('summary counts only current-session readings and keeps the gaps visible', () => {
  const rows = buildSectorRows([live('XLK', 103, 100), live('XLE', 97, 100), live('XLU', 100, 100), dailyOnly('XLV', '2026-11-30', 10, 5)], TZ, NOW);
  const summary = summarizeSectors(rows);
  assert.equal(summary.session, '2026-12-02');
  assert.equal(summary.priced, 3);
  assert.equal(summary.advancing, 1);
  assert.equal(summary.declining, 1);
  assert.equal(summary.unchanged, 1);
  assert.ok(Math.abs(summary.average) < 1e-9);
  assert.equal(summary.strongest.symbol, 'XLK');
  assert.equal(summary.weakest.symbol, 'XLE');
  assert.ok(Math.abs(summary.spread - 6) < 1e-9);
  assert.equal(summary.olderSession, 1);
  assert.equal(summary.notTracked, 7);
  assert.equal(summary.noPrice, 0);
  const empty = summarizeSectors(buildSectorRows([], TZ, NOW));
  assert.equal(empty.average, null);
  assert.equal(empty.strongest, null);
  assert.equal(empty.spread, null);
  assert.equal(empty.notTracked, 11);
});

test('accessible description states the basis, session and missing data', () => {
  const rows = buildSectorRows([live('XLK', 103, 100)], TZ, NOW);
  assert.match(describeSectorRow(rows[0]), /XLK, Technology: \+3\.00% from the previous close, saved quote on 2026-12-02/);
  assert.match(describeSectorRow(rows[1]), /no price data/);
});

test('csv has blank cells for missing data and guards spreadsheet formulas', () => {
  const rows = buildSectorRows([live('XLK', 103, 100)], TZ, NOW);
  rows[1].reason = '=cmd|calc';
  const csv = sectorBreakdownCsv(rows, '2026-12-02T16:30:00Z');
  const lines = csv.trim().split('\r\n');
  assert.equal(lines.length, 12);
  assert.match(lines[1], /^"XLK","Technology","priced",3,103,100,"snapshot","iex"/);
  assert.match(lines[2], /^"XLC","Communication Services","not-tracked","","","",/);
  assert.match(lines[2], /"'=cmd\|calc"/);
  assert.ok(!/,0,/.test(lines[3]));
});
