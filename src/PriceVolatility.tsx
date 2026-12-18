import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { volatilityView } from './priceVolatilityLogic';
import './price-volatility.css';

export default function PriceVolatility({ onCompany }: { onCompany?: (symbol: string) => void }) {
  const { data, loading } = useFolioJson<unknown>('/api/volatility?limit=15');
  const view = volatilityView(data);
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !view) return null;
  return <section className="panel pvo-panel" aria-labelledby="pvo-title">
    <h2 id="pvo-title">How jumpy each company is now</h2>
    <p className="pvo-note">{view.asOf ? `Saved daily closes up to ${view.asOf}. ` : ''}Each watched company's typical daily move now, against its own past year. Top 15 shown.</p>
    <MethodNote><p>{view.note} “Above” is the share of the past year's readings lower than now. Companies with fewer than 120 readings in the past year are left out.</p></MethodNote>
    {view.rows.length === 0 ? <p className="pvo-note">No watched company has a year of saved daily closes to compare with yet.</p> : <div className="pvo-scroll ux-scroll" tabIndex={0} role="region" aria-label="Typical daily move now against the past year, by company"><table className="pvo-table" aria-labelledby="pvo-title">
      <thead><tr><th scope="col">Company</th><th scope="col" className="pvo-num">Now</th><th scope="col" className="pvo-num">Usual</th><th scope="col" className="pvo-num">Above</th></tr></thead>
      <tbody>{view.rows.map(r => <tr key={r.symbol}>
        <th scope="row">{onCompany ? <button type="button" className="pvo-link" onClick={() => onCompany(r.symbol)}>{r.symbol}</button> : r.symbol}{r.name && <span className="pvo-sub">{r.name}</span>}<span className="pvo-sub">past year {r.span}</span>{r.behind && <span className="pvo-sub">{r.behind}</span>}</th>
        <td className="pvo-num">{r.now}</td><td className="pvo-num">{r.usual}</td><td className="pvo-num">{r.rank}</td></tr>)}</tbody></table></div>}
  </section>;
}
