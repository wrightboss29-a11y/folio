// Price axis for the chart: linear, or logarithmic when every shown price is positive. Pure geometry; no data is added.
export type PriceDomain = { min: number; max: number; log: boolean };

/** The padded range of the price axis. A log axis is used only when asked for AND the lowest shown price is above zero. */
export function priceDomain(rawMin: number, rawMax: number, wantLog: boolean): PriceDomain {
  if (!Number.isFinite(rawMin) || !Number.isFinite(rawMax)) return { min: 0, max: 1, log: false };
  if (wantLog && rawMin > 0) {
    const low = Math.log(rawMin), high = Math.log(rawMax), pad = (high - low) * .05 || .01;
    return { min: Math.exp(low - pad), max: Math.exp(high + pad), log: true };
  }
  const pad = (rawMax - rawMin) * .05 || Math.max(rawMax * .01, .01);
  return { min: Math.max(0, rawMin - pad), max: rawMax + pad, log: false };
}

/** Fraction of the axis height (0 at the bottom, 1 at the top) for a price. */
export function priceFraction(value: number, domain: PriceDomain): number {
  const { min, max, log } = domain;
  if (log) return (Math.log(Math.max(value, min)) - Math.log(min)) / ((Math.log(max) - Math.log(min)) || 1);
  return (value - min) / (max - min || 1);
}

/** The price at a fraction of the axis height; used for the grid labels. */
export function priceAtFraction(fraction: number, domain: PriceDomain): number {
  const { min, max, log } = domain;
  return log ? Math.exp(Math.log(min) + (Math.log(max) - Math.log(min)) * fraction) : min + (max - min) * fraction;
}
