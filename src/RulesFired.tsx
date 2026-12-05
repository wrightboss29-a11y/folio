import { useFolioJson } from './useFolioJson';
import { rulesFiredRows, summary, type RulesFiredData } from './rulesFiredLogic';
import './rules-fired.css';

export default function RulesFired({ timezone, days = 30 }: { timezone: string; days?: number }) {
  const { data, loading } = useFolioJson<RulesFiredData>(`/api/alerts/by-rule?days=${days}`);
  const rows = data ? rulesFiredRows(data, timezone) : null;
  // Nothing while loading, and nothing for an older service or a failed read: the panel never appears and then vanishes.
  if (loading || !data || !rows) return null;
  return <section className="panel rf-panel" aria-label="Rules that fired">
    <h2>Rules that fired</h2>
    <p className="rf-note">{summary(data)}</p>
    {rows.length > 0 && <div className="rf-scroll ux-scroll" tabIndex={0} role="region" aria-label="Rules that raised alerts">
      <table className="rf-table">
        <thead><tr><th scope="col">Rule</th><th scope="col">Alerts</th><th scope="col">Latest</th></tr></thead>
        <tbody>{rows.map(r => <tr key={r.ruleId}><th scope="row">{r.text}</th><td>{r.count}</td><td>{r.latest ?? '—'}</td></tr>)}</tbody>
      </table></div>}
    <p className="rf-note">Only alerts where one rule is known are counted; filings, news and reminders are not.</p>
  </section>;
}
