// Cents-safe money helpers: sums are done in whole cents so 0.1 + 0.2 totals $0.30, and a float residue never shows as "-$0.00".
const usdFmt = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const toCents = (v: number) => Math.round(v * 100);
/** Sum of dollar amounts, exact to the cent. */
export const sumMoney = (values: number[]) => values.reduce((s, v) => s + toCents(v), 0) / 100;
/** Dollars rounded to the cent; -0 becomes 0. */
export const roundMoney = (v: number) => toCents(v) / 100 || 0;
/** "$1,234.50", "-$3.00", or "—" when the amount is missing. */
export const formatUsd = (v: number | null | undefined) => v == null || !Number.isFinite(v) ? '—' : usdFmt.format(roundMoney(v));
/** Up (true), down (false) or neither (undefined) once rounded to the cent: a sub-cent residue is not shown as a loss. */
export const moneyDirection = (v: number | null | undefined) => v == null || !Number.isFinite(v) || toCents(v) === 0 ? undefined : v > 0;
