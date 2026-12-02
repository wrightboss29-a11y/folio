export type CashFlowFact = {period_start:string;period_end:string;period_type:string;unit:string;value:number};
/** Only combine reported facts covering the exact same duration and unit. */
export function freeCashFlow(cash: CashFlowFact | undefined, capex: CashFlowFact | undefined): number | null {
  if (!cash || !capex || !cash.period_start || cash.period_start !== capex.period_start || cash.period_end !== capex.period_end || cash.period_type !== capex.period_type || cash.unit !== 'USD' || capex.unit !== 'USD' || !Number.isFinite(cash.value) || !Number.isFinite(capex.value)) return null;
  return cash.value - Math.abs(capex.value);
}

export function reportedMargin(numerator: CashFlowFact | undefined, revenue: CashFlowFact | undefined): number | null {
  if (!numerator || !revenue || !revenue.period_start ||
      numerator.period_start !== revenue.period_start || numerator.period_end !== revenue.period_end ||
      numerator.period_type !== revenue.period_type || numerator.unit !== 'USD' || revenue.unit !== 'USD' ||
      !Number.isFinite(numerator.value) || !Number.isFinite(revenue.value) || revenue.value <= 0) return null;
  const percent = numerator.value / revenue.value * 100;
  return Number.isFinite(percent) ? percent : null;
}
