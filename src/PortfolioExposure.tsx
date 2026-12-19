import { useRef, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { Layers3, PieChart, ShieldAlert } from 'lucide-react';
import type { Instrument } from './types';
import { calculatePortfolioExposure, type ExposurePosition } from './portfolioExposureData';
import { concentrationWarnings, MAX_LIMIT, MIN_LIMIT, parseLimit, readLimit, writeLimit, type WeightRow } from './concentrationLogic';
import './concentration-limit.css';
import { deviceStorage } from './deviceStorage';
import { CopyTableButton, SortableTh } from './TableTools';
import { sortRows, type SortState } from './tableSort';
import './portfolio-exposure.css';

const money = (value: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(value);
const percent = (value: number | null) => value == null ? '—' : `${value.toFixed(1)}%`;

// The Antigravity scenario tool applies one move to the priced positions.
// It deliberately uses no volatility or correlation estimates.
function Scenario({ value, positions, priced, total }: { value: number; positions: ExposurePosition[]; priced: number; total: number }) {
  const [shock, setShock] = useState(-10);
  const [group, setGroup] = useState('all');
  const affected = group === 'all' ? positions : positions.filter(position => position.groups.includes(group));
  const affectedValue = affected.reduce((sum, position) => sum + position.value, 0);
  const change = affectedValue * shock / 100;
  const groups = [...new Set(positions.flatMap(position => position.groups))].sort();
  return <details className="exposure-groups">
    <summary>Test a price-move scenario</summary>
    <div className="exposure-scenario">
      <label>Apply move to
        <select value={group} onChange={event => setGroup(event.target.value)}>
          <option value="all">All priced holdings</option>
          {groups.map(name => <option key={name} value={name}>{name}</option>)}
        </select>
      </label>
      <label>Hypothetical price move
        <select value={shock} onChange={event => setShock(Number(event.target.value))}>
          {[-20, -10, -5, 5, 10, 20].map(level => <option key={level} value={level}>{level > 0 ? '+' : ''}{level}%</option>)}
        </select>
      </label>
      <div><span>Change in value</span><strong className={change > 0 ? 'positive' : change < 0 ? 'negative' : ''}>{change > 0 ? '+' : ''}{money(change)}</strong></div>
      <div><span>Portfolio value after move</span><strong>{money(value + change)}</strong></div>
    </div>
    <p className="exposure-note">Applies the move to {affected.length} priced position{affected.length === 1 ? '' : 's'} ({money(affectedValue)}); other positions stay unchanged. Uses saved prices for {priced} of {total} holdings. Group names can overlap, but each position is counted once in this scenario.</p>
  </details>;
}

type ContextSort = 'symbol' | 'average' | 'range' | 'return21' | 'rsi' | 'drawdown';
// "Completed daily bars": the service's `indicators` add a provisional bar from the live quote, `daily_indicators` do not.
const completed = (item: Instrument) => item.daily_indicators ?? item.indicators;
const CONTEXT_VALUE: Record<ContextSort, (item: Instrument) => number | string | null> = {
  symbol: item => item.symbol, average: item => completed(item).vs_sma252_pct, range: item => completed(item).range52_pct,
  return21: item => completed(item).return21_pct, rsi: item => completed(item).rsi14, drawdown: item => completed(item).drawdown20,
};

function PositionContext({ instruments }: { instruments: Instrument[] }) {
  const [sort, setSort] = useState<SortState<ContextSort>>(null);
  const scope = useRef<HTMLDivElement>(null);
  const held = sortRows(instruments.filter(item => item.position && item.position.quantity > 0), sort, (item, key) => CONTEXT_VALUE[key](item));
  if (!held.length) return null;
  const th = (label: string, key: ContextSort, first: 'asc' | 'desc' = 'desc') => <SortableTh label={label} sortKey={key} sort={sort} onSort={setSort} first={first}/>;
  return <div className="exposure-position-context" ref={scope}><div className="exposure-groups-title"><h3><PieChart size={15}/> Your positions in context</h3><span>Completed daily bars</span><CopyTableButton scope={scope} label="Copy table"/></div><div className="exposure-context-scroll ux-scroll" role="region" aria-label="Your positions in context, scrollable table" tabIndex={0}><table><caption className="ux-sr-only">Your positions in context. Use the column buttons to sort; missing readings stay last.</caption><thead><tr>{th('Company', 'symbol', 'asc')}{th('Vs. 252-session average', 'average')}{th('52-week range', 'range')}{th('21-session return', 'return21')}{th('RSI (14)', 'rsi')}{th('20-session drawdown', 'drawdown')}</tr></thead><tbody>{held.map(item => {
    const ind = completed(item), average = ind.vs_sma252_pct;
    const averageLabel = average == null ? 'Need 252 sessions' : `${average > 0 ? 'Above' : average < 0 ? 'Below' : 'At'} · ${percent(Math.abs(average))}`;
    return <tr key={item.symbol}><th scope="row"><strong>{item.symbol}</strong><small>{item.name}</small></th><td className={average == null ? '' : average >= 0 ? 'positive' : 'negative'}>{averageLabel}</td><td>{ind.range52_pct == null ? '—' : `${ind.range52_pct.toFixed(0)}% of range`}</td><td className={ind.return21_pct == null ? '' : ind.return21_pct >= 0 ? 'positive' : 'negative'}>{percent(ind.return21_pct)}</td><td>{ind.rsi14?.toFixed(0) ?? '—'}</td><td className={ind.drawdown20 == null ? '' : ind.drawdown20 >= 0 ? 'positive' : 'negative'}>{percent(ind.drawdown20)}</td></tr>;
  })}</tbody></table></div><small className="exposure-note">Average, range, RSI, return and drawdown readings are descriptive; they do not establish why a price moved or imply a trade.</small></div>;
}

// The limit is the user's own number, kept on this device. Folio compares saved weights with it and gives no advice.
function ConcentrationLimit({ positions, groups }: { positions: WeightRow[]; groups: WeightRow[] }) {
  const [text, setText] = useState(() => { const saved = readLimit(deviceStorage()); return saved == null ? '' : String(saved); });
  const limit = parseLimit(text);
  const warnings = concentrationWarnings(limit, positions, groups);
  const invalid = text.trim() !== '' && limit == null;
  const lines = [...warnings.positions, ...warnings.groups];
  return <div className="exposure-limit">
    <label>Your concentration limit (%)
      <input type="number" inputMode="decimal" min={MIN_LIMIT} max={MAX_LIMIT} step="any" placeholder="Off" value={text} aria-invalid={invalid || undefined} onChange={event => { setText(event.target.value); writeLimit(deviceStorage(), parseLimit(event.target.value)); }}/>
    </label>
    <div role="status">{invalid ? <small>Enter a number from {MIN_LIMIT} to {MAX_LIMIT}, or leave it empty to turn this off.</small>
      : limit == null ? <small>Optional. Set a percentage and Folio will point out any position or group above it. Saved on this device only.</small>
        : lines.length ? <ul>{lines.map((line, index) => <li key={`${index}-${line}`}>{line}</li>)}</ul> : <small>No priced position or group is above {limit}%.</small>}</div>
  </div>;
}

function PortfolioExposure({ instruments }: { instruments: Instrument[] }) {
  const exposure = calculatePortfolioExposure(instruments);
  if (!exposure.totalPositions) return <section className="portfolio-exposure panel"><div className="exposure-empty"><PieChart size={18}/><div><strong>Portfolio concentration starts with confirmed holdings.</strong><p>Add your current shares in Portfolio to see position concentration and exposure by saved group.</p></div></div></section>;
  if (!exposure.pricedPositions) return <section className="portfolio-exposure panel"><div className="exposure-empty"><ShieldAlert size={18}/><div><strong>Price coverage needed for concentration.</strong><p>{exposure.totalPositions} holding{exposure.totalPositions === 1 ? '' : 's'} entered; none currently has a usable price. Connect daily prices to calculate value-based weights.</p></div></div><PositionContext instruments={instruments}/></section>;

  return <section className="portfolio-exposure panel" aria-label="Portfolio concentration and exposure">
    <header className="exposure-header"><div><span className="eyebrow">POSITION MIX</span><h2>Where your portfolio is concentrated.</h2><p>Weights use currently priced holdings only.</p></div><span className="exposure-value">{money(exposure.pricedValue)} priced</span></header>
    {exposure.pricedPositions < exposure.totalPositions && <p className="exposure-coverage" role="status">{exposure.pricedPositions} of {exposure.totalPositions} holdings priced. Unpriced holdings are excluded from every percentage.</p>}
    <div className="exposure-metrics">
      <article><span>Largest position</span><strong>{exposure.largest?.symbol || '—'} · {percent(exposure.largest?.weight ?? null)}</strong><small>{exposure.largest ? money(exposure.largest.value) : 'No priced holding'}</small></article>
      <article><span>Top three combined</span><strong>{percent(exposure.topThreeWeight)}</strong><small>Of currently priced positions</small></article>
      <article><span>Effective position count</span><strong>{exposure.effectivePositions?.toFixed(1) ?? '—'}</strong><small>Inverse concentration index; not a risk score</small></article>
    </div>
    <ConcentrationLimit positions={exposure.positions.map(item => ({ name: item.symbol, weight: item.weight }))} groups={exposure.groups.map(item => ({ name: item.group, weight: item.weight }))}/>
    <Scenario value={exposure.pricedValue} positions={exposure.positions} priced={exposure.pricedPositions} total={exposure.totalPositions}/>
    {!!exposure.groups.length && <div className="exposure-groups"><div className="exposure-groups-title"><h3><Layers3 size={15}/> Exposure by saved group</h3><span>Groups overlap</span></div>{exposure.groups.map(group => <div className="exposure-group" key={group.group}><div className="exposure-group-label"><strong>{group.group}</strong><span>{percent(group.weight)} · {group.positions} position{group.positions === 1 ? '' : 's'}</span></div><div className="exposure-track"><i style={{ width: `${Math.min(100, group.weight)}%` }}/></div></div>)}</div>}
    <PositionContext instruments={instruments}/>
    <p className="exposure-note">A company in multiple saved groups appears in each group. Group percentages therefore overlap and should not be added. Concentration does not account for correlations, options, cash, taxes, or holdings without prices.</p>
  </section>;
}
export default withPanelBoundary(PortfolioExposure, 'Portfolio exposure');
