import { ArrowDownRight, ArrowUpRight, BarChart3, Minus } from 'lucide-react';
import { withPanelBoundary } from './PanelBoundary';
import { useMemo, useRef, useState } from 'react';
import type { Instrument } from './types';
import { isFreshMarketSnapshot } from './marketBreadth';
import { marketPriceFeedInfo } from './marketPriceFeed';
import { CopyTableButton, SortableTh } from './TableTools';
import { sortRows, type SortState } from './tableSort';
import './relative-strength.css';

type Horizon = 'day' | 'month' | 'quarter' | 'year';
type Reading = { instrument: Instrument; value: number | null; group: string };
const HORIZONS: { id: Horizon; label: string; detail: string; key: string }[] = [
  { id: 'day', label: '1 day', detail: 'latest session', key: 'daily_pct' },
  { id: 'month', label: '1 month', detail: '21 sessions', key: 'return21_pct' },
  { id: 'quarter', label: '1 quarter', detail: '63 sessions', key: 'return63_pct' },
  { id: 'year', label: '52-week trend', detail: 'vs. 252-session average', key: 'vs_sma252_pct' },
];
const median = (values: number[]) => {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b), mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
};
const signed = (value: number | null) => value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(2)}%`;
const dailyQuote = (item: Instrument) => item.daily_quote === undefined ? (item.market_quote ? null : item.quote) : item.daily_quote;

function RelativeStrength({ instruments, timeZone, pricesConfigured, onConnect }: { instruments: Instrument[]; timeZone: string; pricesConfigured: boolean; onConnect: () => void }) {
  const [horizon, setHorizon] = useState<Horizon>('month');
  const [group, setGroup] = useState('All groups');
  const [sort, setSort] = useState<SortState<'symbol' | 'value' | 'diff' | 'rsi' | 'avg'>>(null);
  const scope = useRef<HTMLElement>(null);
  const tracked = useMemo(() => instruments.filter(item => item.verified && item.status === 'watching'), [instruments]);
  const groups = useMemo(() => [...new Set(tracked.flatMap(item => item.groups))].sort((a, b) => a.localeCompare(b)), [tracked]);
  const latestDailySession = useMemo(() => tracked.map(item => dailyQuote(item)?.date).filter((date): date is string => Boolean(date)).sort().at(-1) ?? null, [tracked]);
  const selection = HORIZONS.find(item => item.id === horizon)!;
  const isLive = horizon === 'day' && tracked.some(item => {
    const quote = item.market_quote;
    if (!quote?.timestamp || !quote.previous_close || quote.previous_close <= 0) return false;
    return isFreshMarketSnapshot(quote.timestamp, timeZone, Date.now(), quote.feed);
  });
  const readings: Reading[] = useMemo(() => tracked
    .filter(item => group === 'All groups' || item.groups.includes(group))
    .map(instrument => {
      let value: number | null = (instrument.daily_indicators ?? instrument.indicators)[selection.key] ?? null;
      if (!latestDailySession || dailyQuote(instrument)?.date !== latestDailySession) value = null;
      if (horizon === 'day' && isLive) {
        const quote = instrument.market_quote;
        value = quote && quote.previous_close && quote.previous_close > 0 && isFreshMarketSnapshot(quote.timestamp, timeZone, Date.now(), quote.feed)
          ? (quote.close / quote.previous_close - 1) * 100
          : null;
      }
      return { instrument, value: Number.isFinite(value) ? value : null, group: instrument.groups[0] || 'Ungrouped' };
    }), [tracked, group, selection.key, horizon, isLive, latestDailySession, timeZone]);
  const covered = readings.filter((item): item is Reading & { value: number } => item.value !== null);
  const center = median(covered.map(item => item.value));
  const up = covered.filter(item => item.value > 0).length;
  const down = covered.filter(item => item.value < 0).length;
  const rows = [...readings].sort((a, b) => (b.value ?? -Infinity) - (a.value ?? -Infinity) || a.instrument.symbol.localeCompare(b.instrument.symbol));
  const rankOf = new Map(rows.map((row, index) => [row.instrument.symbol, index + 1]));
  const shown = sortRows(rows, sort, (row, key) => {
    const daily = dailyQuote(row.instrument)?.date === latestDailySession ? (row.instrument.daily_indicators ?? row.instrument.indicators) : {};
    return key === 'symbol' ? row.instrument.symbol : key === 'value' ? row.value : key === 'diff' ? (row.value == null || center == null ? null : row.value - center) : key === 'rsi' ? daily.rsi14 : daily.vs_sma252_pct;
  });
  const freshFeed=tracked.find(item=>item.market_quote&&isFreshMarketSnapshot(item.market_quote.timestamp,timeZone,Date.now(),item.market_quote.feed))?.market_quote?.feed||'iex';
  const asOf = horizon === 'day' && isLive
    ? `${marketPriceFeedInfo(freshFeed).snapshotSummary} · ${marketPriceFeedInfo(freshFeed).freshnessMinutes}-minute freshness window`
    : horizon === 'day'
      ? `Completed daily closes${latestDailySession ? ` · session ending ${latestDailySession}` : ''}`
      : `Completed daily indicators${latestDailySession ? ` · ${latestDailySession}` : ''} · returns exclude dividends`;

  return <section className="panel relative-strength" ref={scope}>
    <header className="relative-strength-head">
      <div><div className="eyebrow">PRICE PERFORMANCE · TRACKED UNIVERSE</div><h2>Relative strength</h2><p>Compare your tracked names across time horizons. This ranks observed price history; it does not explain a move or forecast what comes next.</p></div>
      <span className="relative-strength-stamp"><BarChart3 size={14}/>{asOf}</span>{rows.length > 0 && covered.length > 0 && <CopyTableButton scope={scope} label="Copy table"/>}
    </header>
    <div className="relative-strength-toolbar">
      <div className="relative-strength-horizons" role="group" aria-label="Performance horizon">{HORIZONS.map(item => <button key={item.id} type="button" aria-pressed={horizon === item.id} onClick={() => setHorizon(item.id)}><strong>{item.label}</strong><small>{item.detail}</small></button>)}</div>
      <label>Tracked group<select value={group} onChange={event => setGroup(event.target.value)}><option>All groups</option>{groups.map(item => <option key={item}>{item}</option>)}</select></label>
    </div>
    <div className="relative-strength-summary">
      <article><span>Names with data</span><strong>{covered.length} <small>of {readings.length}</small></strong></article>
      <article><span>Positive</span><strong className="rs-positive">{up}</strong></article>
      <article><span>Negative</span><strong className="rs-negative">{down}</strong></article>
      <article><span>Universe median</span><strong className={center == null ? '' : center >= 0 ? 'rs-positive' : 'rs-negative'}>{signed(center)}</strong></article>
    </div>
    {rows.length && !covered.length ? <div className="movers-empty"><div><strong>No comparable price history for this selection.</strong><p>{pricesConfigured ? 'Check the price provider in Settings and refresh its data. Longer horizons also need enough daily history.' : 'Connect a price source to populate daily history and performance comparisons.'}</p></div><button type="button" className="button secondary" onClick={onConnect}>{pricesConfigured ? 'Check price settings' : 'Connect prices'}</button></div> : rows.length ? <div className="relative-strength-table-wrap ux-scroll" role="region" aria-label="Relative strength table, scrollable" tabIndex={0}><table className="relative-strength-table"><caption className="ux-sr-only">Tracked names ranked by {selection.label}. Rank always follows the performance column; use the column buttons to reorder rows. Missing readings stay last.</caption><thead><tr><th scope="col">Rank</th><SortableTh label="Company" sortKey="symbol" sort={sort} onSort={setSort} first="asc"/><SortableTh label={selection.label} sortKey="value" sort={sort} onSort={setSort}/><SortableTh label="vs. median" sortKey="diff" sort={sort} onSort={setSort}/><SortableTh label="RSI (14)" sortKey="rsi" sort={sort} onSort={setSort}/><SortableTh label="vs. 52-week avg." sortKey="avg" sort={sort} onSort={setSort}/></tr></thead><tbody>{shown.map(row => {
      const difference = row.value == null || center == null ? null : row.value - center;
      const daily = dailyQuote(row.instrument)?.date === latestDailySession ? (row.instrument.daily_indicators ?? row.instrument.indicators) : {};
      const changeIcon = row.value == null ? Minus : row.value >= 0 ? ArrowUpRight : ArrowDownRight;
      const ChangeIcon = changeIcon;
      return <tr key={row.instrument.symbol}>
        <td className="rs-rank">{row.value == null ? '—' : rankOf.get(row.instrument.symbol)}</td>
        <th scope="row"><strong>{row.instrument.symbol}</strong><small>{row.instrument.name}</small></th>
        <td className={row.value == null ? 'rs-missing' : row.value >= 0 ? 'rs-positive' : 'rs-negative'}>{row.value == null ? '—' : <><ChangeIcon size={13}/>{signed(row.value)}</>}</td>
        <td className={difference == null ? 'rs-missing' : difference >= 0 ? 'rs-positive' : 'rs-negative'}>{signed(difference)}</td>
        <td>{daily.rsi14?.toFixed(0) ?? '—'}</td>
        <td className={daily.vs_sma252_pct == null ? 'rs-missing' : daily.vs_sma252_pct >= 0 ? 'rs-positive' : 'rs-negative'}>{signed(daily.vs_sma252_pct)}</td>
      </tr>;
    })}</tbody></table></div> : <p className="relative-strength-empty">No confirmed instruments match this group.</p>}
    <footer>Daily indicators use the latest shared saved session; stale names are excluded. Group membership can overlap. “vs. median” compares against the displayed universe or selected group; missing price history stays blank. The 52-week column is distance from the 252-session average, not a 52-week return.</footer>
  </section>;
}
export default withPanelBoundary(RelativeStrength, 'Relative strength');
