import type { Instrument, Snapshot } from './types';

/** One mover panel (winners or losers) exactly as listed, for pasting into a spreadsheet. Missing values stay empty. */
export function moversCsv(items: Instrument[], panel: string, session: string | null | undefined, exportedAt: string) {
  const records: (string | number | null | undefined)[][] = [['Panel', 'Session', 'Symbol', 'Company', 'Price', 'Daily change %', 'Price source', 'Price observed at', 'Exported at']];
  for (const item of items) {
    const quote = item.market_quote;
    records.push([panel, session, item.symbol, item.name, quote?.close ?? item.quote?.close, item.indicators.daily_pct,
      quote?.feed || item.quote?.source || 'No saved quote', quote?.timestamp || item.quote?.date, exportedAt]);
  }
  return records.map(row => row.map(cell).join(',')).join('\r\n') + '\r\n';
}

type Move = { percent: number };
type HourlyMove = { symbol: string; moves: Record<string, Move | undefined> };

export function cell(value: string | number | null | undefined) {
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : '';
  let text = String(value ?? '');
  if (/^\s*[=+\-@]/.test(text)) text = `'${text}`;
  return `"${text.replaceAll('"', '""')}"`;
}

export function marketScreenCsv(snapshot: Snapshot, hourlyRows: HourlyMove[]) {
  const moves = new Map(hourlyRows.map(row => [row.symbol, row.moves]));
  const header = ['Type', 'Symbol', 'Company', 'Price', 'Daily change %', '1-hour change %', '2-hour change %', 'Price source', 'Price observed at', 'Exported at'];
  const records: (string | number | null | undefined)[][] = [header];
  for (const item of snapshot.instruments.filter(row => row.verified && row.status === 'watching')) {
    const quote = item.market_quote;
    records.push([
      'Tracked company', item.symbol, item.name, quote?.close ?? item.quote?.close,
      item.indicators.daily_pct, moves.get(item.symbol)?.['1']?.percent, moves.get(item.symbol)?.['2']?.percent,
      quote?.feed || item.quote?.source || 'No saved quote', quote?.timestamp || item.quote?.date,
      snapshot.server_time,
    ]);
  }
  for (const item of snapshot.market_benchmarks || []) {
    records.push(['Market benchmark', item.symbol, item.name, item.close, item.change_pct, undefined, undefined,
      item.feed || 'No saved quote', item.timestamp, snapshot.server_time]);
  }
  return records.map(row => row.map(cell).join(',')).join('\r\n') + '\r\n';
}

