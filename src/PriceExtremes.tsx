import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { extremesView } from './priceExtremesLogic';
import './price-extremes.css';

export default function PriceExtremes({ onCompany }: { onCompany?: (symbol: string) => void }) {
  const { data, loading } = useFolioJson<unknown>('/api/extremes');
  const view = extremesView(data);
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !view) return null;
  return <section className="panel pxt-panel" aria-labelledby="pxt-title">
    <h2 id="pxt-title">New highs and lows</h2>
    <p className="pxt-note">{view.asOf ? `Saved daily closes up to ${view.asOf}. ` : ''}Watched companies whose latest close is a new high or low over 20, 60 or 250 saved sessions.</p>
    <MethodNote><p>Watched companies whose latest saved close is above every other close in their last 20, 60 or 250 saved sessions (or below every one), listed under the longest of those, up to 20 highs and 20 lows. Sessions with no saved close are not counted or filled in, and companies with fewer than 20 saved closes are left out. Closes are as your price source adjusted them.</p></MethodNote>
    {view.rows.length === 0 ? <p className="pxt-note">{view.asOf ? "No watched company's latest close is a new high or low over 20 or more saved sessions." : 'No saved daily closes for watched companies yet.'}</p> : <div className="pxt-scroll ux-scroll" tabIndex={0} role="region" aria-label="New highs and lows by company"><table className="pxt-table" aria-labelledby="pxt-title">
      <thead><tr><th scope="col">Company</th><th scope="col" className="pxt-num">Close</th><th scope="col" className="pxt-num">New high or low</th></tr></thead>
      <tbody>{view.rows.map(r => <tr key={r.symbol}>
        <th scope="row">{onCompany ? <button type="button" className="pxt-link" onClick={() => onCompany(r.symbol)}>{r.symbol}</button> : r.symbol}{r.name && <span className="pxt-sub">{r.name}</span>}<span className="pxt-sub">{r.detail}</span></th>
        <td className="pxt-num">{r.close}</td><td className="pxt-num">{r.label}</td></tr>)}</tbody></table></div>}
  </section>;
}
