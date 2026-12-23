import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { rangesView } from './priceRangesLogic';
import './price-ranges.css';

export default function PriceRanges({ onCompany }: { onCompany?: (symbol: string) => void }) {
  const { data, loading } = useFolioJson<unknown>('/api/ranges?limit=10');
  const view = rangesView(data);
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !view) return null;
  return <section className="panel prg-panel" aria-labelledby="prg-title">
    <h2 id="prg-title">Unusually wide sessions</h2>
    <p className="prg-note">{view.asOf ? `Saved daily bars up to ${view.asOf}. ` : ''}Watched companies whose latest session's high-to-low range was widest against their own recent sessions. Top 10 shown.</p>
    <MethodNote><p>Each company's latest saved session's high-to-low range as a % of its close, compared with that company's average over up to 20 earlier saved sessions, widest first. Bars without a recorded high and low are skipped, and companies with fewer than 15 such earlier sessions are left out; nothing is filled in.</p></MethodNote>
    {view.rows.length === 0 ? <p className="prg-note">No watched company has a recorded high and low for its latest session and enough earlier sessions to compare yet.</p> : <div className="prg-scroll ux-scroll" tabIndex={0} role="region" aria-label="Unusually wide sessions by company"><table className="prg-table" aria-labelledby="prg-title">
      <thead><tr><th scope="col">Company</th><th scope="col" className="prg-num">Range</th><th scope="col" className="prg-num">Recent avg</th><th scope="col" className="prg-num">× average</th></tr></thead>
      <tbody>{view.rows.map(r => <tr key={r.symbol}>
        <th scope="row">{onCompany ? <button type="button" className="prg-link" onClick={() => onCompany(r.symbol)}>{r.symbol}</button> : r.symbol}{r.name && <span className="prg-sub">{r.name}</span>}<span className="prg-sub">{r.detail}</span></th>
        <td className="prg-num">{r.range}</td><td className="prg-num">{r.avg}</td><td className="prg-num">{r.ratio}</td></tr>)}</tbody></table></div>}
  </section>;
}
