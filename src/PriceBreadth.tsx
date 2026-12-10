import { useFolioJson } from './useFolioJson';
import { breadthView } from './priceBreadthLogic';
import './price-breadth.css';

export default function PriceBreadth({ onCompany }: { onCompany?: (symbol: string) => void }) {
  const { data, loading } = useFolioJson<unknown>('/api/breadth');
  const view = breadthView(data);
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !view) return null;
  return <section className="panel pbr-panel" aria-labelledby="pbr-title">
    <h2 id="pbr-title">Watchlist breadth</h2>
    <p className="pbr-note">{view.asOf ? `Saved daily closes up to ${view.asOf}. ` : ''}Latest close against the previous back-to-back session, against the company's own average of its last 50 saved closes, and against its previous 19 saved closes. Companies without enough saved closes are counted separately; nothing is filled in. It describes the past only.</p>
    {view.counted === 0 ? <p className="pbr-note">No watched company has a recent saved close yet.</p> : <ul className="pbr-list">
      {view.lines.map(line => <li key={line.key}><details className="pbr-item">
        <summary>{line.summary}</summary>
        {line.groups.filter(grp => grp.symbols.length).map(grp => <p key={grp.label} className="pbr-group"><span className="pbr-label">{grp.label} ({grp.symbols.length}):</span>{' '}
          {grp.symbols.map((s, i) => <span key={s}>{i > 0 && ', '}{onCompany ? <button type="button" className="pbr-link" onClick={() => onCompany(s)}>{s}</button> : s}</span>)}</p>)}
      </details></li>)}
    </ul>}
    {view.behind && <p className="pbr-note">Counted with an older latest close: {view.behind}.</p>}
    {view.stale.length > 0 && <p className="pbr-note">Left out, no saved close within 4 days of the newest: {view.stale.join(', ')}.</p>}
  </section>;
}
