import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { bigMovesView, type BigMoveRow } from './priceBigMovesLogic';
import './price-big-moves.css';

function MoveTable({ title, rows, empty, onCompany }: { title: string; rows: BigMoveRow[]; empty: string; onCompany?: (symbol: string) => void }) {
  return <div className="pbm-col">
    <h3>{title}</h3>
    {rows.length === 0 ? <p className="pbm-note">{empty}</p> : <div className="pbm-scroll ux-scroll" tabIndex={0} role="region" aria-label={title}><table className="pbm-table">
      <thead><tr><th scope="col">Company</th><th scope="col">Date</th><th scope="col" className="pbm-num">Move</th></tr></thead>
      <tbody>{rows.map(r => <tr key={r.key}>
        <th scope="row">{onCompany ? <button type="button" className="pbm-link" onClick={() => onCompany(r.symbol)}>{r.symbol}</button> : r.symbol}{r.name && <span className="pbm-sub">{r.name}</span>}</th>
        <td className="pbm-date">{r.date}</td>
        <td className="pbm-num">{r.move}<span className="pbm-sub">{r.closes}</span></td></tr>)}</tbody></table></div>}
  </div>;
}

export default function PriceBigMoves({ onCompany }: { onCompany?: (symbol: string) => void }) {
  const { data, loading } = useFolioJson<unknown>('/api/big-moves?limit=8');
  const view = bigMovesView(data);
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !view) return null;
  return <section className="panel pbm-panel" aria-labelledby="pbm-title">
    <h2 id="pbm-title">Biggest single-session moves</h2>
    <p className="pbm-note">{view.asOf ? `Saved daily closes up to ${view.asOf}. ` : ''}The largest one-session rises and falls among watched companies over the last year.</p>
    <MethodNote><p>The largest changes from one saved session's close to the next over the last year, across watched companies; a company can appear more than once. A change is skipped when the two closes are more than 4 days apart or another company has a saved session between them, since it would span a missing session. Closes are as the price source adjusted them, so a split the source has not adjusted would look like a big move.</p></MethodNote>
    <div className="pbm-cols">
      <MoveTable title="Largest rises" rows={view.up} empty="No rise between saved sessions yet." onCompany={onCompany} />
      <MoveTable title="Largest falls" rows={view.down} empty="No fall between saved sessions yet." onCompany={onCompany} />
    </div>
  </section>;
}
