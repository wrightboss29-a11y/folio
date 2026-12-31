import { Fragment } from 'react';
import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { upDownView } from './portfolioUpDownLogic';
import './portfolio-up-down.css';

export default function PortfolioUpDown() {
  const { data, loading } = useFolioJson<unknown>('/api/portfolio/up-down');
  const view = upDownView(data);
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !view) return null;
  return <section className="panel pud-panel" aria-labelledby="pud-title">
    <h2 id="pud-title">Up and down sessions by holding</h2>
    <p className="pud-note">{view.asOf ? `Saved daily closes in the year up to ${view.asOf}. ` : ''}How many sessions each holding closed higher or lower over the past year.</p>
    {view.note && <MethodNote><p>{view.note}</p></MethodNote>}
    {view.reason ? <p className="pud-note">{view.reason}</p> : view.rows.length === 0 ? <p className="pud-note">No holding has saved closes to compare yet.</p> : <div className="pud-scroll ux-scroll" tabIndex={0} role="region" aria-label="Up and down sessions by holding"><table className="pud-table" aria-labelledby="pud-title">
      <thead><tr><th scope="col">Holding</th><th scope="col" className="pud-num">Up</th><th scope="col" className="pud-num">Down</th><th scope="col" className="pud-num">Avg up</th><th scope="col" className="pud-num">Avg down</th></tr></thead>
      <tbody>{view.rows.map(r => <Fragment key={r.symbol}><tr>
        <th scope="row">{r.symbol}{r.name && <span className="pud-sub">{r.name}</span>}</th>
        <td className="pud-num">{r.up}</td><td className="pud-num">{r.down}</td><td className="pud-num">{r.avgUp}</td><td className="pud-num">{r.avgDown}</td></tr>
        <tr className="pud-range"><td colSpan={5}>{r.range}</td></tr></Fragment>)}</tbody></table></div>}
  </section>;
}
