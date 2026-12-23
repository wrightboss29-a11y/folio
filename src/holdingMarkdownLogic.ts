import type { Instrument } from './types.ts';
import { signedFixed } from './panelFormat.ts';

const usd = (value: number | null | undefined) => value == null || !Number.isFinite(value) ? '—' : new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 }).format(value);
const signed = (value: number | null | undefined) => { if (value == null || !Number.isFinite(value)) return '—'; const r = +value.toFixed(2); return `${r > 0 ? '+' : r < 0 ? '-' : ''}${usd(Math.abs(r))}`; };
const percent = (value: number | null | undefined) => value == null || !Number.isFinite(value) ? '—' : `${signedFixed(value, 2)}%`;
const escapeCell = (value: string) => value.replace(/\|/g, '\\|').replace(/\s+/g, ' ').trim();

/** Markdown of what Folio holds for one company: your entries and saved prices, nothing estimated. Null when no holding is entered. */
export function holdingMarkdown(item: Instrument, copiedOn: string): string | null {
  if (!item.position || !(item.position.quantity > 0)) return null;
  const quote = item.market_quote ? { close: item.market_quote.close, label: `${item.market_quote.feed.replace(/_/g, ' ')} quote ${item.market_quote.timestamp.slice(0, 10)}` } : item.quote ? { close: item.quote.close, label: `daily close ${item.quote.date}` } : null;
  const m = item.metrics;
  const rows: [string, string][] = [
    ['Shares', String(+item.position.quantity.toFixed(6))], // 0.1 + 0.2 shares saved as 0.30000000000000004 reads 0.3
    ['Average cost', usd(item.position.avg_cost)],
    ['Saved price', quote ? `${usd(quote.close)} (${quote.label})` : '—'],
    ['Market value', usd(m?.value)],
    ['Profit / loss', m?.unrealized == null ? '—' : `${signed(m.unrealized)} (${percent(m.unrealized_pct)})`],
    ['Today', signed(m?.day_change)],
    ['Share of priced holdings', m?.weight == null ? '—' : `${m.weight.toFixed(1)}%`],
  ];
  return [
    `### ${escapeCell(item.symbol)} · ${escapeCell(item.name)}`,
    '',
    '| Item | Value |', '| --- | --- |',
    ...rows.map(([label, value]) => `| ${label} | ${escapeCell(value)} |`),
    '',
    `Groups: ${item.groups.length ? item.groups.map(escapeCell).join(', ') : '—'}`,
    '',
    `_From your Folio entries and saved prices, copied ${copiedOn}. A dash means the data is missing, not zero. Not advice._`,
  ].join('\n');
}
