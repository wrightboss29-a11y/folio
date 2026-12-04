import type { Alert } from './types';
import { ALERTS_CAP, tallyByCompany } from './alertsByCompanyLogic';
import './alerts-by-company.css';

export default function AlertsByCompany({ alerts, timezone, onCompany }: { alerts: Alert[]; timezone: string; onCompany: (symbol: string) => void }) {
  const { rows, shown, noSymbol, oldest } = tallyByCompany(alerts, timezone);
  return <section className="panel abc-panel" aria-label="Alerts by company">
    <h2>Alerts by company</h2>
    {!shown ? <p className="abc-note">No saved alerts yet</p> : <>
      <p className="abc-note">Counts come from your latest {ALERTS_CAP} saved alerts ({shown} shown{oldest ? `, oldest ${oldest}` : ''}).{noSymbol ? ` ${noSymbol} without a company are not listed.` : ''}</p>
      {rows.length ? <div className="abc-scroll ux-scroll" tabIndex={0} role="region" aria-label="Companies with the most saved alerts">
        <table className="abc-table">
          <thead><tr><th scope="col">Company</th><th scope="col">Alerts</th><th scope="col">Unread</th><th scope="col">Latest</th></tr></thead>
          <tbody>{rows.map(r => <tr key={r.symbol}>
            <th scope="row"><button type="button" className="abc-link" onClick={() => onCompany(r.symbol)}>{r.symbol}</button></th>
            <td>{r.total}</td><td>{r.unread}</td><td>{r.last ?? '—'}</td></tr>)}</tbody>
        </table></div> : <p className="abc-note">None of these alerts are tied to a company.</p>}
    </>}
  </section>;
}
