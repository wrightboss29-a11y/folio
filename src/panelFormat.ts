// Shared formatters for the insight panels' logic files.
export const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const usdFmt = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 });
export const usd = (v: number) => usdFmt.format(v);
export const signedPercent = (v: unknown) => isNum(v) ? `${v > 0 ? '+' : ''}${v.toFixed(2)}%` : '—';
