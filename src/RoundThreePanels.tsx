import { useMemo, useState } from 'react';
import { useFolioJson } from './useFolioJson';
import type { Instrument } from './types';
import { COMPARE_DAYS, COMPARE_KEY, compareView, returnsView, savedSelection, toggleSymbol, upcomingView, type CompareData, type ReturnsData, type UpcomingData } from './roundThreeLogic';
import SymbolLink, { type CompanyLink } from './SymbolLink';
import './round-two-panels.css';
import './round-three-panels.css';

export function ReturnsRow({ symbol }: { symbol: string }) {
  const { data, loading } = useFolioJson<ReturnsData>(`/api/instruments/${encodeURIComponent(symbol)}/returns`);
  const view = returnsView(data);
  return <div className="r3-returns" role="group" aria-label="Returns">
    <strong>Returns</strong>
    {loading ? <span className="insight-empty">Loading…</span>
      : !view ? <span className="insight-empty">Returns are unavailable right now.</span>
        : <><ul>{view.chips.map(c => <li key={c.key} className={`r3-ret r3-${c.tone}`}><span>{c.label}</span><b>{c.text}</b></li>)}</ul>
          <small>{view.asOf ? `As of ${view.asOf}` : 'As of —'}</small></>}
  </div>;
}

const W = 600, H = 220;

export function ComparePanel({ instruments }: { instruments: Instrument[] }) {
  const symbols = useMemo(() => [...new Set(instruments.map(i => i.symbol).filter(Boolean))].sort(), [instruments]);
  const [selected, setSelected] = useState<string[]>(() => {
    let raw: string | null = null;
    try { raw = localStorage.getItem(COMPARE_KEY); } catch { raw = null; }
    return savedSelection(raw, symbols);
  });
  const [filter, setFilter] = useState('');
  const [days, setDays] = useState<number>(90);
  const pick = (s: string) => {
    const next = toggleSymbol(selected, s);
    setSelected(next);
    try { localStorage.setItem(COMPARE_KEY, JSON.stringify(next)); } catch { /* storage blocked: selection lasts for this visit */ }
  };
  const ready = selected.length >= 2;
  const { data, loading } = useFolioJson<CompareData>(ready ? `/api/compare?symbols=${selected.map(encodeURIComponent).join(',')}&days=${days}` : null);
  const view = compareView(data, W, H);
  const shown = symbols.filter(s => selected.includes(s) || s.toLowerCase().includes(filter.trim().toLowerCase()));
  return <section className="panel insight-panel r3-compare" aria-label="Compare">
    <div className="insight-head"><div><h2>Compare</h2><p>Price indexed to 100 at each ticker's first point. Pick 2 to 5.</p></div>
      <div className="r2-seg" role="group" aria-label="Compare window">
        {COMPARE_DAYS.map(d => <button type="button" key={d} aria-pressed={days === d} onClick={() => setDays(d)}>{d}D</button>)}
      </div></div>
    {!symbols.length ? <p className="insight-empty">Add tickers to compare them.</p> : <>
      <input className="r3-filter" type="search" value={filter} onChange={e => setFilter(e.target.value)} placeholder="Filter tickers" aria-label="Filter tickers" />
      <div className="r3-picks" role="group" aria-label="Tickers to compare">
        {shown.map(s => <button type="button" key={s} aria-pressed={selected.includes(s)} disabled={!selected.includes(s) && selected.length >= 5} onClick={() => pick(s)}>{s}</button>)}
        {!shown.length && <span className="insight-empty">No ticker matches.</span>}
      </div></>}
    {!ready ? (symbols.length ? <p className="insight-empty">Pick at least two tickers.</p> : null)
      : loading ? <p className="insight-empty" role="status">Loading comparison…</p>
        : !view ? <p className="insight-empty">The comparison is unavailable right now.</p>
          : !view.lines.length ? <p className="insight-empty">No price history for these tickers in this window.</p>
            : <>
              <svg className="r3-chart" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-hidden="true">
                {view.baseline !== null && <line className="r3-base" x1="0" x2={W} y1={view.baseline} y2={view.baseline} />}
                {view.lines.map(l => l.segments.map((d, k) => <path key={`${l.symbol}-${k}`} className={`r3-line r3-s${l.index}`} d={d} />))}
              </svg>
              <ul className="r3-legend">{view.lines.map(l => <li key={l.symbol}><i className={`r3-sw r3-s${l.index}`} /><strong>{l.symbol}</strong> {l.last}</li>)}
                {view.empty.map(s => <li key={s}><strong>{s}</strong> no data</li>)}</ul>
              <table className="sr-only"><caption>Last indexed value (start = 100), {days} days</caption>
                <thead><tr><th scope="col">Ticker</th><th scope="col">Last value</th><th scope="col">Date</th></tr></thead>
                <tbody>{view.lines.map(l => <tr key={l.symbol}><th scope="row">{l.symbol}</th><td>{l.last}</td><td>{l.lastDate}</td></tr>)}
                  {view.empty.map(s => <tr key={s}><th scope="row">{s}</th><td>—</td><td>—</td></tr>)}</tbody></table>
            </>}
  </section>;
}

export function UpcomingHoldings({ link }: { link?: CompanyLink }) {
  const { data, loading } = useFolioJson<UpcomingData>('/api/portfolio/upcoming?days=30');
  const items = upcomingView(data);
  return <section className="panel insight-panel r3-upcoming" aria-label="Upcoming for your holdings">
    <div className="insight-head"><div><h2>Upcoming for your holdings</h2><p>Saved events in the next 30 days.</p></div></div>
    {loading ? <p className="insight-empty" role="status">Loading events…</p>
      : !items ? <p className="insight-empty">Upcoming events are unavailable right now.</p>
        : !items.length ? <p className="insight-empty">No saved events for your holdings in the next 30 days.</p>
          : <ul className="r3-events">{items.map((e, i) => <li key={i}><time dateTime={e.date}>{e.label}</time><span className="r2-chip"><SymbolLink symbol={e.symbol} link={link}/></span><span className="r3-title">{e.title}{e.kind ? <i> · {e.kind}</i> : null}</span></li>)}</ul>}
  </section>;
}
