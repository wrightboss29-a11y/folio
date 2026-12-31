import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { driftView } from './leveragedDriftLogic';
import './leveraged-drift.css';

export default function LeveragedDrift({ onCompany }: { onCompany?: (symbol: string) => void }) {
  const { data, loading } = useFolioJson<unknown>('/api/leveraged-drift');
  const view = driftView(data);
  if (loading || !view || view.rows.length === 0) return null;  // no leveraged fund with a stated multiple and a mapped stock: no panel
  return <section className="panel lvd-panel" aria-labelledby="lvd-title">
    <h2 id="lvd-title">Leveraged funds vs their stock</h2>
    <p className="lvd-note">Each fund's own change next to its stated multiple of the stock's change over the same saved sessions.</p>
    <MethodNote><p>{view.note} The multiple comes from each fund's official name. Daily resetting means a fund's multi-day change is not a fixed multiple of the stock's; the gap shows how far apart they ended up, which includes fees and financing. A span is skipped, with the reason, when either side is missing a saved session.</p></MethodNote>
    <div className="lvd-scroll ux-scroll" tabIndex={0} role="region" aria-label="Leveraged fund drift"><table className="lvd-table">
      <thead><tr><th scope="col">Fund</th>{view.windows.map(w => <th key={w} scope="col">{w}</th>)}</tr></thead>
      <tbody>{view.rows.map(r => <tr key={r.symbol}>
        <th scope="row">{onCompany ? <button type="button" className="lvd-link" onClick={() => onCompany(r.symbol)}>{r.symbol}</button> : r.symbol}<span className="lvd-sub">{r.label}</span></th>
        {r.cells.map((c, i) => <td key={i}>{c.reason ? <span className="lvd-sub">{c.reason}</span> : <><strong>{c.main}</strong><span className="lvd-sub">{c.sub}</span></>}</td>)}</tr>)}</tbody></table></div>
  </section>;
}
