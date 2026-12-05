import { useFolioJson } from './useFolioJson';
import { drawdownsView } from './priceDrawdownsLogic';
import './price-drawdowns.css';

export default function PriceDrawdowns({ onCompany }: { onCompany?: (symbol: string) => void }) {
  const { data, loading } = useFolioJson<unknown>('/api/drawdowns?limit=10');
  const view = drawdownsView(data);
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !view) return null;
  return <section className="panel pdd-panel" aria-labelledby="pdd-title">
    <h2 id="pdd-title">Deepest falls in the last year</h2>
    <p className="pdd-note">{view.asOf ? `Saved daily closes up to ${view.asOf}. ` : ''}The largest drop from one saved close to a later, lower one, for companies with at least 60 saved closes. "Now vs year high" compares the latest saved close with the highest saved close in the same year. Missing sessions are not filled in, so a fall inside a gap in the saved data can be missed. Top 10 shown.</p>
    {view.rows.length === 0 ? <p className="pdd-note">No watched company has 60 or more saved closes up to the newest session yet.</p> : <div className="pdd-scroll ux-scroll" tabIndex={0} role="region" aria-label="Deepest falls by company"><table className="pdd-table" aria-labelledby="pdd-title">
      <thead><tr><th scope="col">Company</th><th scope="col" className="pdd-num">Largest fall</th><th scope="col" className="pdd-num">Now vs year high</th></tr></thead>
      <tbody>{view.rows.map(r => <tr key={r.symbol}>
        <th scope="row">{onCompany ? <button type="button" className="pdd-link" onClick={() => onCompany(r.symbol)}>{r.symbol}</button> : r.symbol}{r.name && <span className="pdd-sub">{r.name}</span>}<span className="pdd-sub">{r.span}</span>{r.covers && <span className="pdd-sub">{r.covers}</span>}</th>
        <td className="pdd-num">{r.fall}</td><td className="pdd-num">{r.fromHigh}</td></tr>)}</tbody></table></div>}
  </section>;
}
