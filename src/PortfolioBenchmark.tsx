import { useState } from 'react';
import { useFolioJson } from './useFolioJson';
import { vsBenchmarkView } from './portfolioBenchmarkLogic';
import './round-five-panels.css';
import './portfolio-benchmark.css';

const RANGES = [{ days: 30, label: '1M' }, { days: 90, label: '3M' }, { days: 365, label: '1Y' }];

export default function PortfolioBenchmark() {
  const [days, setDays] = useState(90);
  const { data, loading } = useFolioJson<unknown>(`/api/portfolio/vs-benchmark?days=${days}`);
  const view = loading ? null : vsBenchmarkView(data);
  // While loading, the figures keep their place with "—" so the panels below do not jump.
  const figures = view?.ok ? view : { holdings: '—', benchmark: '—', gap: ' ', range: loading ? 'Loading…' : 'Comparison is unavailable right now.' };
  return <section className="panel pvb-panel" aria-labelledby="pvb-title" aria-busy={loading}>
    <div className="pvb-head"><h2 id="pvb-title">Your holdings vs SPY</h2>
      <div className="r5-ranges" role="group" aria-label="Comparison range">{RANGES.map(r =>
        <button type="button" key={r.days} className={'r5-range' + (days === r.days ? ' active' : '')} aria-pressed={days === r.days} onClick={() => setDays(r.days)}>{r.label}</button>)}</div></div>
    {view && !view.ok ? <p className="pvb-note">{view.message}</p> : <>
      <dl className="pvb-figures"><div><dt>Your holdings</dt><dd>{figures.holdings}</dd></div><div><dt>SPY</dt><dd>{figures.benchmark}</dd></div></dl>
      <p className="pvb-gap">{figures.gap}</p>{view?.ok && view.falls && <p className="pvb-gap">{view.falls}</p>}<p className="pvb-note" role={loading ? 'status' : undefined}>{figures.range}</p>
      {view?.ok && view.rows.length > 1 && <div className="pvb-scroll ux-scroll" tabIndex={0} role="region" aria-labelledby="pvb-each">
        <table className="pvb-table"><caption id="pvb-each">Each holding over the same dates</caption>
          <thead><tr><th scope="col">Holding</th><th scope="col" className="pvb-num">Change</th><th scope="col" className="pvb-num">vs SPY, points</th><th scope="col" className="pvb-num pvb-share" title="Points each holding adds to your holdings' total change">Share of change, pts</th></tr></thead>
          <tbody>{view.rows.map(r => <tr key={r.symbol}><th scope="row">{r.symbol}</th><td className="pvb-num">{r.change}</td><td className="pvb-num">{r.vs}</td><td className="pvb-num">{r.adds}</td></tr>)}</tbody></table></div>}</>}
    {view?.note && <p className="pvb-note">{view.note}</p>}
  </section>;
}
