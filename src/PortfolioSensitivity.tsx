import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { sensitivityView } from './portfolioSensitivityLogic';
import './portfolio-sensitivity.css';

export default function PortfolioSensitivity() {
  const { data, loading } = useFolioJson<unknown>('/api/portfolio/sensitivity');
  const view = sensitivityView(data);
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !view) return null;
  return <section className="panel pse-panel" aria-labelledby="pse-title">
    <h2 id="pse-title">How your holdings move with SPY</h2>
    <p className="pse-note">{view.asOf ? `Saved daily closes in the year up to ${view.asOf}. ` : ''}How closely each holding's daily moves followed SPY's over the past year.</p>
    {view.note && <MethodNote><p>{view.note}</p></MethodNote>}
    {view.reason ? <p className="pse-note">{view.reason}</p> : view.rows.length > 0 && <div className="pse-scroll ux-scroll" tabIndex={0} role="region" aria-label="Beta and correlation with SPY by holding"><table className="pse-table" aria-labelledby="pse-title">
      <thead><tr><th scope="col">Holding</th><th scope="col" className="pse-num">Beta to SPY</th><th scope="col" className="pse-num">Correlation</th><th scope="col" className="pse-num">Sessions</th></tr></thead>
      <tbody>{view.rows.map(r => <tr key={r.symbol}>
        <th scope="row">{r.symbol}{r.name && <span className="pse-sub">{r.name}</span>}{r.short && <span className="pse-sub">fewer than 60 shared sessions</span>}{r.flat && <span className="pse-sub">no price movement in these sessions</span>}{r.behind && <span className="pse-sub">{r.behind}</span>}</th>
        <td className="pse-num">{r.beta}</td><td className="pse-num">{r.correlation}</td><td className="pse-num">{r.sessions}</td></tr>)}</tbody></table></div>}
  </section>;
}
