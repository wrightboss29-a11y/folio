import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { gapsView } from './priceGapsLogic';
import './price-gaps.css';

export default function PriceGaps({ onCompany }: { onCompany?: (symbol: string) => void }) {
  const { data, loading } = useFolioJson<unknown>('/api/gaps?limit=10');
  const view = gapsView(data);
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !view) return null;
  return <section className="panel pgp-panel" aria-labelledby="pgp-title">
    <h2 id="pgp-title">Opening gaps</h2>
    <p className="pgp-note">{view.asOf ? `Saved daily bars up to ${view.asOf}. ` : ''}Watched companies whose latest session opened furthest from the previous close. Top 10 shown.</p>
    <MethodNote><p>How far each company's latest saved session opened from the previous saved close, largest either way first. "Open to close" is how that session moved after the open. Companies without a recorded open, or with missing sessions between the two bars, are left out; missing data is not filled in.</p></MethodNote>
    {view.rows.length === 0 ? <p className="pgp-note">No watched company has a recorded open and a previous saved close for its latest session yet.</p> : <div className="pgp-scroll ux-scroll" tabIndex={0} role="region" aria-label="Opening gaps by company"><table className="pgp-table" aria-labelledby="pgp-title">
      <thead><tr><th scope="col">Company</th><th scope="col" className="pgp-num">Gap at open</th><th scope="col" className="pgp-num">Open to close</th></tr></thead>
      <tbody>{view.rows.map(r => <tr key={r.symbol}>
        <th scope="row">{onCompany ? <button type="button" className="pgp-link" onClick={() => onCompany(r.symbol)}>{r.symbol}</button> : r.symbol}{r.name && <span className="pgp-sub">{r.name}</span>}<span className="pgp-sub">{r.span}</span>{r.source && <span className="pgp-sub">{r.source}</span>}</th>
        <td className="pgp-num">{r.gap}</td><td className="pgp-num">{r.openToClose}</td></tr>)}</tbody></table></div>}
  </section>;
}
