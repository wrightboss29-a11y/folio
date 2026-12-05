import { useState } from 'react';
import { useFolioJson } from './useFolioJson';
import { vsBenchmarkView } from './portfolioBenchmarkLogic';
import './portfolio-benchmark.css';

const RANGES = [{ days: 30, label: '1M' }, { days: 90, label: '3M' }, { days: 365, label: '1Y' }];

export default function PortfolioBenchmark() {
  const [days, setDays] = useState(90);
  const { data, loading } = useFolioJson<unknown>(`/api/portfolio/vs-benchmark?days=${days}`);
  const view = vsBenchmarkView(data);
  // Hidden on an older service (no such route); while a new range loads the previous numbers are not shown.
  if (!loading && !view) return null;
  return <section className="panel pvb-panel" aria-labelledby="pvb-title">
    <div className="pvb-head"><h2 id="pvb-title">Your holdings vs SPY</h2>
      <div className="pvb-ranges" role="group" aria-label="Range">{RANGES.map(r =>
        <button type="button" key={r.days} className={'pvb-range' + (days === r.days ? ' active' : '')} aria-pressed={days === r.days} onClick={() => setDays(r.days)}>{r.label}</button>)}</div></div>
    {loading || !view ? <p className="pvb-note" role="status">Loading…</p>
      : view.ok ? <>
        <dl className="pvb-figures"><div><dt>Your holdings</dt><dd>{view.holdings}</dd></div><div><dt>SPY</dt><dd>{view.benchmark}</dd></div></dl>
        <p className="pvb-gap">{view.gap}</p><p className="pvb-note">{view.range}</p></>
      : <p className="pvb-note">{view.message}</p>}
    {view?.note && <p className="pvb-note">{view.note}</p>}
  </section>;
}
