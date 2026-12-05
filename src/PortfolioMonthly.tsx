import { useFolioJson } from './useFolioJson';
import { monthlyView } from './portfolioMonthlyLogic';
import './portfolio-monthly.css';

export default function PortfolioMonthly() {
  const { data, loading } = useFolioJson<unknown>('/api/portfolio/monthly?months=12');
  const view = loading ? null : monthlyView(data);
  if (!view) return null;
  return <section className="panel pmm-panel" aria-labelledby="pmm-title">
    <h2 id="pmm-title">Month by month</h2>
    {!view.ok ? <p className="pmm-note">{view.message}</p> : <>
      <div className="pmm-scroll ux-scroll" tabIndex={0} role="region" aria-label="Month by month change of your holdings and SPY">
        <table className="pmm-table">
          <thead><tr><th scope="col">Month</th><th scope="col" className="pmm-num">Your holdings</th><th scope="col" className="pmm-num">SPY</th><th scope="col" className="pmm-num">Difference (points)</th></tr></thead>
          <tbody>{view.rows.map(r => <tr key={r.key}><th scope="row">{r.month}{r.partial && '*'}</th><td className="pmm-num">{r.holdings}</td><td className="pmm-num">{r.benchmark}</td><td className="pmm-num">{r.gap}</td></tr>)}</tbody>
        </table></div>
      {view.footnotes.map(f => <p key={f} className="pmm-note">{f}</p>)}</>}
    {view.note && <p className="pmm-note">{view.note}</p>}
  </section>;
}
