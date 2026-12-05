import { useEffect, useState } from 'react';
import { request } from './api';
import { gapLabel, lastSeenLabel, normalizeQuiet, QUIET_WINDOWS, type QuietCoverage } from './coverageGapsLogic.ts';
import './coverage-gaps.css';

export default function CoverageGaps({ timezone, onCompany }: { timezone?: string; onCompany?: (symbol: string) => void }) {
  const [days, setDays] = useState(14);
  const [data, setData] = useState<QuietCoverage | null>(null);

  useEffect(() => {
    let active = true;
    request(`/api/coverage/quiet?days=${days}`)
      .then(result => { if (active) setData(normalizeQuiet(result)); })
      .catch(() => { if (active) setData(null); }); // old service (404) or offline: show nothing
    return () => { active = false; };
  }, [days]);

  if (!data) return null;
  return <section className="panel coverage-gaps" aria-labelledby="coverage-gaps-title">
    <div className="coverage-gaps-head">
      <h3 id="coverage-gaps-title">Coverage gaps <span>{data.companies.length}</span></h3>
      <label>Window <select value={days} onChange={event => setDays(Number(event.target.value))}>
        {QUIET_WINDOWS.map(value => <option key={value} value={value}>{value} days</option>)}
      </select></label>
    </div>
    <p>Tracked companies with no saved news or filings in this window. This shows where Folio has nothing saved, not what is happening to the company.</p>
    {data.companies.length === 0 ? <p>Every tracked company has a saved news item or filing in the last {data.days} days.</p> :
      <ul>{data.companies.map(company => <li key={company.symbol}>
        {onCompany ? <button type="button" className="coverage-gaps-symbol" onClick={() => onCompany(company.symbol)}>{company.symbol}</button> : <strong>{company.symbol}</strong>}
        <span className="coverage-gaps-name">{company.name}</span>
        <span className="coverage-gaps-state">{gapLabel(company, data.days)}</span>
        <small>{lastSeenLabel(company, timezone)}</small>
      </li>)}</ul>}
  </section>;
}
