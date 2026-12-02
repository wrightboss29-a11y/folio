export type AnalyticsStrategy = 'long_call' | 'call_spread' | 'long_put' | 'put_spread' | 'call_credit' | 'put_credit' | 'covered_call' | 'protective_put' | 'cash_put' | 'long_straddle' | 'long_strangle';
export type OptionLeg = { type: 'call' | 'put'; strike: number; sign: 1 | -1 };
export type OptionAnalytics = {
  modelNetPremium: number;
  deltaShares: number;
  gammaSharesPerDollar: number;
  thetaDollarsPerDay: number;
  vegaDollarsPerPoint: number;
  expectedMoveDollars: number;
  probabilityProfit: number;
};

export type MarginHealth = {
  equity: number;
  marketValue: number;
  equityRatio: number | null;
  maintenanceEquity: number;
  cushion: number;
  breachAtPrice: number | null;
  belowMaintenance: boolean;
};

export function returnPercent(profitOrLoss: number, capitalAtRisk: number): number | null {
  if (!Number.isFinite(profitOrLoss) || !Number.isFinite(capitalAtRisk) || capitalAtRisk <= 0) return null;
  return profitOrLoss / capitalAtRisk * 100;
}

export type OutperformanceCounts = { tested: number; smoothTwoX: number; volatileTwoX: number; margin: number };

/** Counts only the supplied illustrative endpoints; this is not a probability estimate. */
export function countScenarioOutperformance(rows: { option: number; leveraged: number; leveragedVolatile: number; margin: number }[]): OutperformanceCounts {
  const valid = rows.filter(row => [row.option, row.leveraged, row.leveragedVolatile, row.margin].every(Number.isFinite));
  return {
    tested: valid.length,
    smoothTwoX: valid.filter(row => row.option > row.leveraged).length,
    volatileTwoX: valid.filter(row => row.option > row.leveragedVolatile).length,
    margin: valid.filter(row => row.option > row.margin).length,
  };
}

/** A transparent end-of-period maintenance check, not a broker liquidation model. */
export function analyzeMarginHealth({ price, shares, loan, borrowingRatePct, days, maintenancePct }: {
  price: number; shares: number; loan: number; borrowingRatePct: number; days: number; maintenancePct: number;
}): MarginHealth | null {
  if (![price, shares, loan, borrowingRatePct, days, maintenancePct].every(Number.isFinite)
    || price < 0 || shares < 0 || loan < 0 || borrowingRatePct < 0 || days < 0 || maintenancePct < 0 || maintenancePct >= 100) return null;
  const debt = loan * (1 + borrowingRatePct / 100 * days / 365);
  const marketValue = price * shares;
  const equity = marketValue - debt;
  const maintenanceEquity = marketValue * maintenancePct / 100;
  const denominator = shares * (1 - maintenancePct / 100);
  return {
    equity,
    marketValue,
    equityRatio: marketValue > 0 ? equity / marketValue : null,
    maintenanceEquity,
    cushion: equity - maintenanceEquity,
    breachAtPrice: denominator > 0 ? debt / denominator : null,
    belowMaintenance: equity < maintenanceEquity,
  };
}

export function normalCdf(x: number): number {
  const z = Math.abs(x);
  const t = 1 / (1 + 0.2316419 * z);
  const density = Math.exp(-0.5 * z * z) / Math.sqrt(2 * Math.PI);
  const tail = density * t * (0.319381530 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  return x >= 0 ? 1 - tail : tail;
}

function legMetrics(spot: number, leg: OptionLeg, years: number, sigma: number, rate: number) {
  const rootTime = Math.sqrt(years);
  const d1 = (Math.log(spot / leg.strike) + (rate + sigma * sigma / 2) * years) / (sigma * rootTime);
  const d2 = d1 - sigma * rootTime;
  const density = Math.exp(-0.5 * d1 * d1) / Math.sqrt(2 * Math.PI);
  const discount = Math.exp(-rate * years);
  const call = leg.type === 'call';
  const price = call
    ? spot * normalCdf(d1) - leg.strike * discount * normalCdf(d2)
    : leg.strike * discount * normalCdf(-d2) - spot * normalCdf(-d1);
  const delta = call ? normalCdf(d1) : normalCdf(d1) - 1;
  const gamma = density / (spot * sigma * rootTime);
  const thetaYear = -spot * density * sigma / (2 * rootTime)
    + (call ? -rate * leg.strike * discount * normalCdf(d2) : rate * leg.strike * discount * normalCdf(-d2));
  const vega = spot * density * rootTime;
  return { price, delta, gamma, thetaYear, vega };
}

export function optionLegs(strategy: AnalyticsStrategy, first: number, second: number): OptionLeg[] {
  if (strategy === 'covered_call') return [{ type: 'call', strike: first, sign: -1 }];
  if (strategy === 'protective_put') return [{ type: 'put', strike: first, sign: 1 }];
  if (strategy === 'cash_put') return [{ type: 'put', strike: first, sign: -1 }];
  if (strategy === 'long_straddle') return [{ type: 'put', strike: first, sign: 1 }, { type: 'call', strike: first, sign: 1 }];
  if (strategy === 'long_strangle') return [{ type: 'put', strike: first, sign: 1 }, { type: 'call', strike: second, sign: 1 }];
  if (strategy === 'long_call') return [{ type: 'call', strike: first, sign: 1 }];
  if (strategy === 'call_spread') return [{ type: 'call', strike: first, sign: 1 }, { type: 'call', strike: second, sign: -1 }];
  if (strategy === 'long_put') return [{ type: 'put', strike: first, sign: 1 }];
  if (strategy === 'put_spread') return [{ type: 'put', strike: first, sign: 1 }, { type: 'put', strike: second, sign: -1 }];
  if (strategy === 'call_credit') return [{ type: 'call', strike: first, sign: -1 }, { type: 'call', strike: second, sign: 1 }];
  return [{ type: 'put', strike: first, sign: -1 }, { type: 'put', strike: second, sign: 1 }];
}

/** Expiration P/L per share, including underlying shares where the strategy owns them. */
export function optionPositionPnlAtExpiry(strategy: AnalyticsStrategy, terminal: number, spot: number, first: number, second: number, premium: number): number {
  let payoff: number;
  if (strategy === 'long_call') payoff = Math.max(terminal - first, 0);
  else if (strategy === 'call_spread') payoff = Math.max(0, Math.min(terminal - first, second - first));
  else if (strategy === 'long_put') payoff = Math.max(first - terminal, 0);
  else if (strategy === 'put_spread') payoff = Math.max(0, Math.min(first - terminal, first - second));
  else if (strategy === 'call_credit') payoff = -Math.max(0, Math.min(terminal - first, second - first));
  else if (strategy === 'put_credit') payoff = -Math.max(0, Math.min(first - terminal, first - second));
  else if (strategy === 'covered_call') payoff = terminal - spot - Math.max(terminal - first, 0);
  else if (strategy === 'protective_put') payoff = terminal - spot + Math.max(first - terminal, 0);
  else if (strategy === 'long_straddle') payoff = Math.max(first - terminal, 0) + Math.max(terminal - first, 0);
  else if (strategy === 'long_strangle') payoff = Math.max(first - terminal, 0) + Math.max(terminal - second, 0);
  else payoff = -Math.max(first - terminal, 0); // cash-secured put
  const credit = strategy === 'call_credit' || strategy === 'put_credit' || strategy === 'covered_call' || strategy === 'cash_put';
  return payoff + (credit ? premium : -premium);
}

export function analyzeOptionStrategy({
  strategy, spot, first, second, days, impliedVolatilityPct, riskFreeRatePct, premium, contracts, breakeven, upperBreakeven,
}: {
  strategy: AnalyticsStrategy; spot: number; first: number; second: number; days: number;
  impliedVolatilityPct: number; riskFreeRatePct: number; premium: number; contracts: number; breakeven: number; upperBreakeven?: number;
}): OptionAnalytics | null {
  if (!(spot > 0 && first > 0 && days > 0 && impliedVolatilityPct > 0 && premium >= 0 && contracts > 0)) return null;
  const years = days / 365;
  const sigma = impliedVolatilityPct / 100;
  const rate = riskFreeRatePct / 100;
  if (!Number.isFinite(years + sigma + rate) || sigma > 5 || rate < 0 || rate > 1) return null;
  const legs = optionLegs(strategy, first, second);
  const values = legs.map(leg => ({ leg, model: legMetrics(spot, leg, years, sigma, rate) }));
  const positionSize = 100 * contracts;
  const signedValue = values.reduce((sum, x) => sum + x.model.price * x.leg.sign, 0);
  const creditStrategy = strategy === 'call_credit' || strategy === 'put_credit' || strategy === 'covered_call' || strategy === 'cash_put';
  const profitableAbove = strategy === 'long_call' || strategy === 'call_spread' || strategy === 'put_credit' || strategy === 'covered_call' || strategy === 'protective_put' || strategy === 'cash_put';
  const sigmaMove = sigma * Math.sqrt(years);
  const twoSided = strategy === 'long_straddle' || strategy === 'long_strangle';
  let probabilityProfit: number;
  if (twoSided && upperBreakeven != null && upperBreakeven > breakeven) {
    const lowerZ = breakeven > 0 ? (Math.log(breakeven / spot) - (rate - sigma * sigma / 2) * years) / sigmaMove : -Infinity;
    const upperZ = (Math.log(upperBreakeven / spot) - (rate - sigma * sigma / 2) * years) / sigmaMove;
    probabilityProfit = (breakeven > 0 ? normalCdf(lowerZ) : 0) + 1 - normalCdf(upperZ);
  }
  else if (strategy === 'protective_put' && first > breakeven) probabilityProfit = 1;
  else if (breakeven <= 0) probabilityProfit = profitableAbove ? 1 : 0;
  else {
    const z = (Math.log(breakeven / spot) - (rate - sigma * sigma / 2) * years) / sigmaMove;
    probabilityProfit = profitableAbove ? 1 - normalCdf(z) : normalCdf(z);
  }
  return {
    modelNetPremium: creditStrategy ? -signedValue : signedValue,
    deltaShares: values.reduce((sum, x) => sum + x.model.delta * x.leg.sign, 0) * positionSize,
    gammaSharesPerDollar: values.reduce((sum, x) => sum + x.model.gamma * x.leg.sign, 0) * positionSize,
    thetaDollarsPerDay: values.reduce((sum, x) => sum + x.model.thetaYear * x.leg.sign, 0) / 365 * positionSize,
    vegaDollarsPerPoint: values.reduce((sum, x) => sum + x.model.vega * x.leg.sign, 0) / 100 * positionSize,
    expectedMoveDollars: spot * sigmaMove,
    probabilityProfit: Math.max(0, Math.min(1, probabilityProfit)),
  };
}
