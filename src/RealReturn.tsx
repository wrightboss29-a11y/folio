import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { realReturnView } from './realReturnLogic';
import './real-return.css';

export default function RealReturn() {
  const { data, loading } = useFolioJson<unknown>('/api/portfolio/real-return');
  const view = realReturnView(data);
  if (loading || !view) return null;
  return <section className="panel rtn-panel" aria-labelledby="rtn-title">
    <h2 id="rtn-title">Your return vs SPY</h2>
    {view.reason ? <p className="rtn-empty">{view.reason}</p> : <>
      <p className="rtn-period">{view.period}</p>
      <div className="rtn-grid">{view.stats.map(s => <div key={s.label} className="rtn-stat"><span>{s.label}</span><strong>{s.value}</strong><small>{s.sub}</small></div>)}</div>
    </>}
    <MethodNote><p>{view.note} Value is shares held at each date's saved close plus tracked cash. Deposits, withdrawals and positions you opened count as money moving in or out; buys, sells, dividends, interest and fees stay inside. Dates where a held name has no saved close are skipped and the period spans them. SPY is price change only, so the time-weighted figure is the fair comparison.</p></MethodNote>
  </section>;
}
