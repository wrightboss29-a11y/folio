// Text for "copy this price and time" on the chart. Only fields the saved bar actually has are included.
type CopyBar = { open?: number; high?: number; low?: number; close: number; volume?: number };

const num = (value: number | undefined) => value != null && Number.isFinite(value) ? value.toFixed(2) : null;

export function barCopyText(symbol: string, when: string, bar: CopyBar): string {
  const detail = ([['open', bar.open], ['high', bar.high], ['low', bar.low]] as const)
    .flatMap(([label, value]) => num(value) ? [`${label} ${num(value)}`] : []);
  const volume = bar.volume != null && Number.isFinite(bar.volume) && bar.volume > 0 ? `, volume ${Math.round(bar.volume)}` : '';
  return `${symbol} ${when}: close ${num(bar.close) ?? 'unavailable'}${detail.length ? ` (${detail.join(', ')})` : ''}${volume} (saved price)`;
}
