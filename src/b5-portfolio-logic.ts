// Pure helpers for the B5 portfolio hub (GET /api/portfolio/b5). Missing data stays null and reads "—"; nothing is estimated.
import { formatUsd } from './portfolioMoney.ts';
import { signedMoney } from './portfolioTable.ts';

export type B5Holding = {
  symbol: string; quantity: number | null; avg_cost: number | null; cost: number | null; last_close: number | null; last_date: string | null;
  value: number | null; unrealized: number | null; realized: number; fees: number; buys: number; sells: number;
  first_held_at: string | null; first_held_source: 'ledger' | 'change_log' | null; month_start_date: string | null; month_change: number | null;
  weight_now: number | null; weight_then: number | null;
};
export type B5Portfolio = {
  holdings: B5Holding[]; drift: { days: number; from: string | null; to: string | null };
  totals: { realized: number; fees: number; unrealized: number | null; value: number | null; priced: number; held: number; oldest_close: string | null; newest_close: string | null };
  cash: { balance: number; as_of: string } | null; note: string;
};

const num = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const DAY = 86_400_000;
const dayOf = (iso: string) => Date.parse(iso.slice(0, 10) + 'T00:00:00Z');

/** Whole days from a timestamp to `now`; null when unknown or in the future. */
export function daysHeld(since: string | null, now: number): number | null {
  if (!since) return null;
  const t = Date.parse(since);
  return Number.isNaN(t) || t > now ? null : Math.floor((now - t) / DAY);
}

export const isB5Portfolio = (d: unknown): d is B5Portfolio => !!d && typeof d === 'object' && Array.isArray((d as B5Portfolio).holdings) && !!(d as B5Portfolio).totals;

const pts = (v: number) => `${v <= -0.05 ? '−' : v >= 0.05 ? '+' : ''}${Math.abs(v).toFixed(1)} pts`;

export type B5Row = { symbol: string; held: boolean; unrealized: string; realized: string; fees: string; trades: string; since: string; month: string; drift: string; asOf: string; stale: boolean };

/** One display row per holding (and per closed position with recorded realized P/L). */
export function holdingRows(d: B5Portfolio, now: number): B5Row[] {
  const newest = d.totals.newest_close;
  return d.holdings.map(h => {
    const held = num(h.quantity) && h.quantity > 0;
    const days = daysHeld(h.first_held_at, now);
    const trades = [h.buys ? `${h.buys} buy${h.buys === 1 ? '' : 's'}` : '', h.sells ? `${h.sells} sell${h.sells === 1 ? '' : 's'}` : ''].filter(Boolean).join(' · ');
    return {
      symbol: h.symbol, held,
      unrealized: held ? signedMoney(h.unrealized) : 'closed',
      realized: signedMoney(h.realized), fees: num(h.fees) && h.fees ? formatUsd(h.fees) : '—', trades: trades || '—',
      since: !held || !h.first_held_at || days == null ? '—' : `${h.first_held_at.slice(0, 10)} · ${days} day${days === 1 ? '' : 's'}${h.first_held_source === 'change_log' ? ' (entered by hand)' : ''}`,
      month: num(h.month_change) ? signedMoney(h.month_change) : '—',
      drift: num(h.weight_then) && num(h.weight_now) ? `${h.weight_then.toFixed(1)}% → ${h.weight_now.toFixed(1)}% (${pts(h.weight_now - h.weight_then)})` : '—',
      asOf: h.last_date ?? (held ? 'no saved close' : '—'),
      stale: !!(h.last_date && newest && (dayOf(newest) - dayOf(h.last_date)) / DAY >= 2),
    };
  });
}

/** Largest and smallest month-to-date dollar change among holdings that have one. */
export function monthLeaders(d: B5Portfolio): { best: B5Holding; worst: B5Holding | null } | null {
  const rows = d.holdings.filter(h => num(h.month_change)).sort((a, b) => b.month_change! - a.month_change! || a.symbol.localeCompare(b.symbol));
  if (!rows.length) return null;
  return { best: rows[0], worst: rows.length > 1 ? rows[rows.length - 1] : null };
}

/** Recorded cash and its share of holdings plus cash. The share needs a priced total and a cash total at or above zero. */
export function cashView(d: B5Portfolio): { balance: string; share: string; negative: boolean; asOf: string } | null {
  if (!d.cash || !num(d.cash.balance)) return null;
  const { balance } = d.cash, value = d.totals.value;
  const share = num(value) && balance >= 0 && value + balance > 0 ? `${(balance / (value + balance) * 100).toFixed(1)}%` : '—';
  return { balance: formatUsd(balance), share, negative: Math.round(balance * 100) < 0, asOf: (d.cash.as_of || '').slice(0, 10) };
}

// ---- holdings changes since the last visit: a local snapshot of quantity and average cost, compared on the next visit ----
export const SNAPSHOT_KEY = 'folio-b5-holdings-snapshot-v1';
export type Snapshot = { at: number; holdings: Record<string, [number, number]> };

export function snapshotOf(d: B5Portfolio, at: number): Snapshot {
  const holdings: Record<string, [number, number]> = {};
  for (const h of d.holdings) if (num(h.quantity) && h.quantity > 0 && num(h.avg_cost)) holdings[h.symbol] = [h.quantity, h.avg_cost];
  return { at, holdings };
}

export function readSnapshot(raw: string | null): Snapshot | null {
  try {
    const s = JSON.parse(raw ?? '');
    return s && num(s.at) && s.holdings && typeof s.holdings === 'object' ? s : null;
  } catch { return null; }
}

const shares = (n: number) => String(+n.toFixed(6));
/** Plain list of what differs between two snapshots, sorted by ticker. */
export function holdingChanges(before: Snapshot, after: Snapshot): string[] {
  const out: string[] = [];
  for (const s of [...new Set([...Object.keys(before.holdings), ...Object.keys(after.holdings)])].sort()) {
    const a = before.holdings[s], b = after.holdings[s];
    if (!a) out.push(`${s}: added, ${shares(b[0])} shares`);
    else if (!b) out.push(`${s}: no longer held (was ${shares(a[0])} shares)`);
    else {
      if (shares(a[0]) !== shares(b[0])) out.push(`${s}: ${shares(a[0])} → ${shares(b[0])} shares`);
      if (Math.round(a[1] * 100) !== Math.round(b[1] * 100)) out.push(`${s}: average cost ${formatUsd(a[1])} → ${formatUsd(b[1])}`);
    }
  }
  return out;
}

const cell = (v: string | number | null) => { if (typeof v === 'number') return Number.isFinite(v) ? String(v) : ''; const t = v == null ? '' : String(v); return '"' + (/^[=+\-@\t\r]/.test(t) ? "'" + t : t).replace(/"/g, '""') + '"'; };
/** The hub's figures as CSV, values as the service sent them; empty cells are missing data, not zero. */
export function holdingsCsv(d: B5Portfolio): string {
  const head = ['Symbol', 'Shares', 'Average cost', 'Cost', 'Saved close', 'Close date', 'Value', 'Unrealized', 'Realized (recorded)', 'Fees (recorded)', 'Buys', 'Sells', 'Held in Folio since', 'Month change', 'Weight then %', 'Weight now %'];
  const rows = d.holdings.map(h => [h.symbol, h.quantity, h.avg_cost, h.cost, h.last_close, h.last_date, h.value, h.unrealized, h.realized, h.fees, h.buys, h.sells, h.first_held_at, h.month_change,
    num(h.weight_then) ? +h.weight_then.toFixed(2) : null, num(h.weight_now) ? +h.weight_now.toFixed(2) : null]);
  return [head, ...rows].map(r => r.map(cell).join(',')).join('\r\n') + '\r\n';
}
