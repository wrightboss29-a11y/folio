// Shared formatters for the insight panels' logic files.
export const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const usdFmt = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 });
export const usd = (v: number) => usdFmt.format(v);
/** Rounded text with a plus only when positive; the sign comes from the rounded value, so a tiny loss never reads "-0.00". */
export const signedFixed = (v: number, digits: number) => { const r = +v.toFixed(digits); return `${r > 0 ? '+' : ''}${r.toFixed(digits)}`; };
export const signedPercent = (v: unknown) => isNum(v) ? `${signedFixed(v, 2)}%` : '—';
