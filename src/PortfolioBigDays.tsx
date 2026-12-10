import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { bigDaysView, type BigDayRow } from './portfolioBigDaysLogic';
import './portfolio-big-days.css';

function Table({ id, caption, rows }: { id: string; caption: string; rows: BigDayRow[] }) {
  return <div className="pbd-scroll ux-scroll" tabIndex={0} role="region" aria-labelledby={id}><table className="pbd-table">
    <caption id={id}>{caption}</caption>
    <thead><tr><th scope="col">Session</th><th scope="col" className="pbd-num">Your holdings</th><th scope="col" className="pbd-num">SPY</th></tr></thead>
    <tbody>{rows.map(r => <tr key={r.date}><th scope="row">{r.date}<span className="pbd-sub">from {r.from}</span></th><td className="pbd-num">{r.pct}</td><td className="pbd-num">{r.spy}</td></tr>)}</tbody>
  </table></div>;
}

export default function PortfolioBigDays() {
  const { data, loading } = useFolioJson<unknown>('/api/portfolio/big-days');
  const view = bigDaysView(data);
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !view) return null;
  return <section className="panel pbd-panel" aria-labelledby="pbd-title">
    <h2 id="pbd-title">Your holdings' biggest days</h2>
    <p className="pbd-note">{view.start && view.end ? `${view.sessions} session-to-session changes from ${view.start} to ${view.end}, in the past year. ` : ''}The largest one-session rises and falls in the value of what you hold now, priced at today's quantities, so not a record of past performance.</p>
    {view.note && <MethodNote><p>{view.note}</p></MethodNote>}
    {view.reason ? <p className="pbd-note">{view.reason}</p> : <>
      {view.rises.length > 0 ? <Table id="pbd-rises" caption="Largest rises" rows={view.rises}/> : <p className="pbd-note">No rise between back-to-back sessions in this period.</p>}
      {view.falls.length > 0 ? <Table id="pbd-falls" caption="Largest falls" rows={view.falls}/> : <p className="pbd-note">No fall between back-to-back sessions in this period.</p>}
    </>}
  </section>;
}
