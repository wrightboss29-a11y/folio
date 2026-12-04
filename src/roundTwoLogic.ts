// Pure helpers for the Movers, Week ahead, diagnostics and backup-check panels.
// Missing or malformed data becomes an explicit empty result, never a zero.

export type MoverWindow = '1d' | '5d' | '1m';
export const MOVER_WINDOWS: { id: MoverWindow; label: string; long: string }[] = [
  { id: '1d', label: '1D', long: 'one day' }, { id: '5d', label: '5D', long: 'five days' }, { id: '1m', label: '1M', long: 'one month' },
];
type Mover = { symbol?: string; name?: string | null; change_pct?: number | null; last?: number | null };
export type MoversData = { window?: string; as_of?: string | null; gainers?: Mover[]; losers?: Mover[]; gainers_total?: number; losers_total?: number; unpriced?: number };
export type WeekData = { from?: string; to?: string; days?: { date?: string; weekday?: string; events?: { symbol?: string | null; title?: string; kind?: string }[] }[]; total?: number };
export type BackupCheckData = { name?: string; ok?: boolean; message?: string | null; instruments?: number | null };

import { isNum as num, signedFixed, usd as price } from './panelFormat.ts';

function moverRows(list: Mover[] | undefined) {
  if (!Array.isArray(list)) return [];
  return list.filter(m => m && typeof m.symbol === 'string' && m.symbol).map(m => ({
    symbol: m.symbol as string, name: typeof m.name === 'string' && m.name ? m.name : '',
    percent: num(m.change_pct) ? `${signedFixed(m.change_pct, 2)}%` : '—',
    last: num(m.last) ? price(m.last) : '—',
  }));
}

export function moversView(data: MoversData | null | undefined) {
  if (!data || (!Array.isArray(data.gainers) && !Array.isArray(data.losers))) return null;
  const unpriced = num(data.unpriced) && data.unpriced > 0 ? data.unpriced : 0;
  return {
    gainers: moverRows(data.gainers), losers: moverRows(data.losers), unpriced,
    note: [
      unpriced ? `${unpriced} ticker${unpriced === 1 ? ' has' : 's have'} no data for this window` : '',
      ...([['gainers', data.gainers, data.gainers_total], ['losers', data.losers, data.losers_total]] as const)
        .filter(([, list, total]) => Array.isArray(list) && num(total) && total > list.length)
        .map(([name, list, total]) => `showing the biggest ${list!.length} of ${total} ${name}`),
    ].filter(Boolean).join(' · '),
  };
}

const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;
export function weekView(data: WeekData | null | undefined) {
  if (!data || !Array.isArray(data.days)) return null;
  const days = data.days.filter(d => d && typeof d.date === 'string').map(d => {
    const m = ISO.exec(d.date as string);
    // UTC avoids a one-day shift in zones behind UTC.
    const label = m ? new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' }) : (d.date as string);
    const events = (Array.isArray(d.events) ? d.events : []).filter(e => e && typeof e === 'object').map(e => ({
      symbol: typeof e.symbol === 'string' && e.symbol ? e.symbol : '—', title: typeof e.title === 'string' ? e.title : '', kind: typeof e.kind === 'string' ? e.kind.replaceAll('_', ' ') : '',
    }));
    return { date: d.date as string, weekday: typeof d.weekday === 'string' ? d.weekday : '', label, events };
  });
  const total = num(data.total) ? data.total : days.reduce((n, d) => n + d.events.length, 0);
  return { days, total };
}

export function diagnosticsText(data: unknown): string | null {
  return data && typeof data === 'object' && !Array.isArray(data) ? JSON.stringify(data, null, 2) : null;
}

export function backupCheckText(data: BackupCheckData | null | undefined): string {
  if (!data || typeof data.ok !== 'boolean') return 'Check unavailable right now.';
  const count = num(data.instruments) ? ` · ${data.instruments} instrument${data.instruments === 1 ? '' : 's'}` : ' · — instruments';
  const msg = typeof data.message === 'string' && data.message ? ` · ${data.message}` : '';
  return `${data.ok ? 'OK' : 'Not OK'}${count}${msg}`;
}
