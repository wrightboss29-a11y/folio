import test from 'node:test';
import assert from 'node:assert/strict';
import { buildGroupTrendMap, quoteSessionKey, isFreshMarketSnapshot } from '../src/marketBreadth.ts';

test('live comparisons exclude stale, future and prior-session prints', () => {
  const now = Date.parse('2026-10-20T04:05:00Z');
  assert.equal(isFreshMarketSnapshot('2026-10-20T04:00:00Z', 'America/New_York', now), true);
  assert.equal(isFreshMarketSnapshot('2026-10-20T03:59:00Z', 'America/New_York', now), false);
  assert.equal(isFreshMarketSnapshot('2026-10-20T04:06:00Z', 'America/New_York', now), false);
  assert.equal(isFreshMarketSnapshot('2026-10-20T03:40:00Z', 'America/New_York', now), false);
});

test('an unchanged quote expires as time passes during a refresh outage', () => {
  const timestamp='2026-11-30T18:00:00Z';
  assert.equal(isFreshMarketSnapshot(timestamp,'America/New_York',Date.parse('2026-11-30T18:14:59Z'),'iex'),true);
  assert.equal(isFreshMarketSnapshot(timestamp,'America/New_York',Date.parse('2026-11-30T18:15:01Z'),'iex'),false);
});

test('quote session groups live prints from different tickers on the same market day', () => {
  assert.equal(quoteSessionKey('2026-10-19T19:54:12Z'), quoteSessionKey('2026-10-19T20:01:44Z'));
  assert.equal(quoteSessionKey('2026-10-19T20:01:44Z'), quoteSessionKey('2026-10-20T00:01:44Z'));
  assert.notEqual(quoteSessionKey('2026-10-20T00:01:44Z'), quoteSessionKey('2026-10-20T04:01:44Z'));
  assert.equal(quoteSessionKey('2026-10-19'), '2026-10-19');
});

function instrument(symbol, { groups = ['AI'], status = 'watching', verified = true, close, sma50, vs_sma252_pct, return21_pct, volatility20_pct } = {}) {
  return { symbol, groups, status, verified, quote: close == null ? null : { close }, indicators: { sma50: sma50 ?? null, vs_sma252_pct: vs_sma252_pct ?? null, return21_pct: return21_pct ?? null, volatility20_pct: volatility20_pct ?? null } };
}

test('group breadth uses eligible names as denominators and medians for return and risk', () => {
  const rows = buildGroupTrendMap([
    instrument('AAA', { groups: ['AI', 'Compute'], close: 120, sma50: 100, vs_sma252_pct: 20, return21_pct: 10, volatility20_pct: 30 }),
    instrument('BBB', { groups: ['AI'], close: 80, sma50: 100, vs_sma252_pct: -10, return21_pct: -4, volatility20_pct: 50 }),
    instrument('CCC', { groups: ['AI'] }),
    instrument('NOPE', { groups: ['AI'], status: 'sold', close: 200, sma50: 100, vs_sma252_pct: 40 }),
    instrument('UNCERTAIN', { groups: ['AI'], verified: false, close: 200, sma50: 100, vs_sma252_pct: 40 }),
  ]);
  const ai = rows.find(row => row.group === 'AI');
  assert.equal(ai.names, 3);
  assert.deepEqual(ai.above50, { above: 1, covered: 2, percent: 50 });
  assert.deepEqual(ai.above252, { above: 1, covered: 2, percent: 50 });
  assert.equal(ai.medianReturn21, 3);
  assert.equal(ai.medianVolatility20, 40);
  assert.equal(rows.find(row => row.group === 'Compute').names, 1);
});

test('missing history remains unavailable instead of counting as below average', () => {
  const [row] = buildGroupTrendMap([instrument('AAA')]);
  assert.deepEqual(row.above50, { above: 0, covered: 0, percent: null });
  assert.deepEqual(row.above252, { above: 0, covered: 0, percent: null });
  assert.equal(row.medianReturn21, null);
  assert.equal(row.medianVolatility20, null);
});

test('groups without confirmed watching names are excluded', () => {
  assert.deepEqual(buildGroupTrendMap([
    instrument('OLD', { status: 'sold' }),
    instrument('CHECK', { verified: false }),
  ]), []);
});
