import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { streaksView, type StreakRow } from './priceStreaksLogic';
import './price-streaks.css';

// `timezone` is accepted so the panel mounts like its neighbours; the as-of date is a market date and is not converted.
export default function PriceStreaks({ onCompany }: { timezone?: string; onCompany?: (symbol: string) => void }) {
  const { data, loading } = useFolioJson<unknown>('/api/streaks?limit=10');
  const view = streaksView(data);
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !view) return null;
  const list = (label: string, rows: StreakRow[]) => <div className="ps-group">
    <h3>{label}</h3>
    {rows.length ? <ul className="ps-list">{rows.map(r => <li key={r.symbol}>
      {onCompany ? <button type="button" className="ps-link" title={r.name || undefined} onClick={() => onCompany(r.symbol)}>{r.symbol}</button> : <strong>{r.symbol}</strong>}
      <span className="ps-text">{r.text}</span><span className="ps-move">{r.move}</span></li>)}</ul> : <p className="ps-note">None</p>}
  </div>;
  return <section className="panel ps-panel" aria-label="Close streaks">
    <h2>Close streaks</h2>
    <p className="ps-note">{view.asOf ? `Daily closes up to ${view.asOf}. ` : ''}Companies on a run of higher or lower closes. Longest 10 shown on each side.</p>
    <MethodNote><p>A run of 2 or more sessions closing above, or below, the one before. An equal close ends it.</p></MethodNote>
    {view.up.length + view.down.length === 0 ? <p className="ps-note">No streaks of 2 or more sessions right now.</p> : <div className="ps-cols">{list('Higher closes', view.up)}{list('Lower closes', view.down)}</div>}
  </section>;
}
