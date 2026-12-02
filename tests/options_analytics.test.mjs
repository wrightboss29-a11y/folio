import test from 'node:test';
import assert from 'node:assert/strict';
import { analyzeMarginHealth, analyzeOptionStrategy, countScenarioOutperformance, optionLegs, optionPositionPnlAtExpiry, returnPercent } from '../src/optionsAnalytics.ts';

const near = (actual, expected, tolerance = 0.01) => assert.ok(Math.abs(actual - expected) <= tolerance, `${actual} was not within ${tolerance} of ${expected}`);

test('at-the-money one-year call matches Black–Scholes reference values', () => {
  const result = analyzeOptionStrategy({ strategy: 'long_call', spot: 100, first: 100, second: 0, days: 365, impliedVolatilityPct: 20, riskFreeRatePct: 0, premium: 7.9656, contracts: 1, breakeven: 100 });
  assert.ok(result);
  near(result.modelNetPremium, 7.9656, 0.002);
  near(result.deltaShares, 53.982, 0.1);
  near(result.gammaSharesPerDollar, 1.9947, 0.02);
  near(result.thetaDollarsPerDay, -1.0875, 0.01);
  near(result.vegaDollarsPerPoint, 39.695, 0.1);
});

test('debit spread Greeks combine long and short legs and scale with contracts', () => {
  const one = analyzeOptionStrategy({ strategy: 'call_spread', spot: 100, first: 100, second: 110, days: 60, impliedVolatilityPct: 50, riskFreeRatePct: 0, premium: 2, contracts: 1, breakeven: 102 });
  const three = analyzeOptionStrategy({ strategy: 'call_spread', spot: 100, first: 100, second: 110, days: 60, impliedVolatilityPct: 50, riskFreeRatePct: 0, premium: 2, contracts: 3, breakeven: 102 });
  const longCall = analyzeOptionStrategy({ strategy: 'long_call', spot: 100, first: 100, second: 0, days: 60, impliedVolatilityPct: 50, riskFreeRatePct: 0, premium: 2, contracts: 1, breakeven: 102 });
  assert.ok(one && three && longCall);
  near(three.deltaShares, one.deltaShares * 3, 1e-8);
  near(three.thetaDollarsPerDay, one.thetaDollarsPerDay * 3, 1e-8);
  assert.ok(one.modelNetPremium > 0 && one.modelNetPremium < longCall.modelNetPremium, 'the debit spread should be worth less than its long call leg alone');
});

test('credit structures measure profitability on the correct side of break-even', () => {
  const callCredit = analyzeOptionStrategy({ strategy: 'call_credit', spot: 100, first: 105, second: 110, days: 60, impliedVolatilityPct: 40, riskFreeRatePct: 0, premium: 1.5, contracts: 1, breakeven: 106.5 });
  const putCredit = analyzeOptionStrategy({ strategy: 'put_credit', spot: 100, first: 95, second: 90, days: 60, impliedVolatilityPct: 40, riskFreeRatePct: 0, premium: 1.5, contracts: 1, breakeven: 93.5 });
  assert.ok(callCredit && putCredit);
  assert.ok(callCredit.probabilityProfit > 0.5, 'call credit spread should be profitable below its break-even in this setup');
  assert.ok(putCredit.probabilityProfit > 0.5, 'put credit spread should be profitable above its break-even in this setup');
  assert.ok(callCredit.modelNetPremium > 0 && putCredit.modelNetPremium > 0);
});

test('margin health estimates maintenance breach price and flags terminal breach', () => {
  const clear = analyzeMarginHealth({ price: 100, shares: 20, loan: 1000, borrowingRatePct: 12, days: 60, maintenancePct: 25 });
  const breached = analyzeMarginHealth({ price: 60, shares: 20, loan: 1000, borrowingRatePct: 12, days: 60, maintenancePct: 25 });
  const worthless = analyzeMarginHealth({ price: 0, shares: 20, loan: 1000, borrowingRatePct: 12, days: 60, maintenancePct: 25 });
  assert.ok(clear && breached && worthless);
  assert.notEqual(clear.breachAtPrice, null);
  near(clear.breachAtPrice, 67.98, 0.02);
  assert.equal(clear.belowMaintenance, false);
  assert.equal(breached.belowMaintenance, true);
  assert.equal(worthless.belowMaintenance, true);
  assert.ok(breached.cushion < 0);
});

test('margin health rejects invalid maintenance and financing inputs', () => {
  assert.equal(analyzeMarginHealth({ price: 100, shares: 20, loan: 1000, borrowingRatePct: 12, days: 60, maintenancePct: 100 }), null);
  assert.equal(analyzeMarginHealth({ price: 100, shares: 20, loan: 1000, borrowingRatePct: -1, days: 60, maintenancePct: 25 }), null);
});

test('returns normalize outcomes against the stated risk capital', () => {
  near(returnPercent(150, 1000), 15);
  near(returnPercent(-125, 1000), -12.5);
  assert.equal(returnPercent(10, 0), null);
  assert.equal(returnPercent(Number.NaN, 100), null);
});

test('outperformance counts compare only supplied endpoints and do not count ties', () => {
  const counts = countScenarioOutperformance([
    { option: 20, leveraged: 10, leveragedVolatile: 25, margin: 15 },
    { option: -10, leveraged: -10, leveragedVolatile: -20, margin: -5 },
    { option: 4, leveraged: 3, leveragedVolatile: 3, margin: 3 },
    { option: Number.NaN, leveraged: 0, leveragedVolatile: 0, margin: 0 },
  ]);
  assert.deepEqual(counts, { tested: 3, smoothTwoX: 2, volatileTwoX: 2, margin: 2 });
});

test('covered calls include the shares and cap gains above the call strike', () => {
  near(optionPositionPnlAtExpiry('covered_call', 100, 100, 110, 0, 2), 2);
  near(optionPositionPnlAtExpiry('covered_call', 120, 100, 110, 0, 2), 12);
  assert.deepEqual(optionLegs('covered_call', 110, 0), [{ type: 'call', strike: 110, sign: -1 }]);
});

test('protective puts include the shares and limit the downside below the put strike', () => {
  near(optionPositionPnlAtExpiry('protective_put', 0, 100, 95, 0, 3), -8);
  near(optionPositionPnlAtExpiry('protective_put', 95, 100, 95, 0, 3), -8);
  near(optionPositionPnlAtExpiry('protective_put', 120, 100, 95, 0, 3), 17);
  assert.deepEqual(optionLegs('protective_put', 95, 0), [{ type: 'put', strike: 95, sign: 1 }]);
});

test('cash-secured puts cap gains at the credit and show assignment loss', () => {
  near(optionPositionPnlAtExpiry('cash_put', 100, 100, 95, 0, 2), 2);
  near(optionPositionPnlAtExpiry('cash_put', 0, 100, 95, 0, 2), -93);
  assert.deepEqual(optionLegs('cash_put', 95, 0), [{ type: 'put', strike: 95, sign: -1 }]);
});

test('long straddles and strangles include both option legs and break-even wings', () => {
  near(optionPositionPnlAtExpiry('long_straddle', 100, 100, 100, 100, 10), -10);
  near(optionPositionPnlAtExpiry('long_straddle', 120, 100, 100, 100, 10), 10);
  near(optionPositionPnlAtExpiry('long_straddle', 80, 100, 100, 100, 10), 10);
  near(optionPositionPnlAtExpiry('long_strangle', 100, 100, 90, 110, 8), -8);
  near(optionPositionPnlAtExpiry('long_strangle', 80, 100, 90, 110, 8), 2);
  near(optionPositionPnlAtExpiry('long_strangle', 120, 100, 90, 110, 8), 2);
  assert.deepEqual(optionLegs('long_straddle', 100, 100), [{ type: 'put', strike: 100, sign: 1 }, { type: 'call', strike: 100, sign: 1 }]);
  assert.deepEqual(optionLegs('long_strangle', 90, 110), [{ type: 'put', strike: 90, sign: 1 }, { type: 'call', strike: 110, sign: 1 }]);
});

test('two-sided option probability combines both profitable tails', () => {
  const straddle = analyzeOptionStrategy({ strategy: 'long_straddle', spot: 100, first: 100, second: 100, days: 60, impliedVolatilityPct: 60, riskFreeRatePct: 0, premium: 15, contracts: 1, breakeven: 85, upperBreakeven: 115 });
  const strangle = analyzeOptionStrategy({ strategy: 'long_strangle', spot: 100, first: 90, second: 110, days: 60, impliedVolatilityPct: 60, riskFreeRatePct: 0, premium: 12, contracts: 1, breakeven: 78, upperBreakeven: 122 });
  assert.ok(straddle && strangle);
  assert.ok(straddle.probabilityProfit > 0 && straddle.probabilityProfit < 1);
  assert.ok(strangle.probabilityProfit > 0 && strangle.probabilityProfit < 1);
});

test('protective-put model recognizes a put floor above total share and premium cost', () => {
  const result = analyzeOptionStrategy({ strategy: 'protective_put', spot: 100, first: 110, second: 0, days: 60, impliedVolatilityPct: 40, riskFreeRatePct: 0, premium: 5, contracts: 1, breakeven: 105 });
  assert.ok(result);
  assert.equal(result.probabilityProfit, 1);
});
