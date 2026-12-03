import { useEffect, useState } from 'react';
import { request } from './api';
import { useFolioJson } from './useFolioJson';
import { capabilityRows, sessionLabel, type Capabilities, type MarketSession } from './serviceStatusLogic';
import './service-status.css';

/** Compact market-session chip; refreshes every 60 s. A failed request shows "Session hours unavailable". */
export function MarketSessionChip() {
  const [session, setSession] = useState<MarketSession | null>(null);
  useEffect(() => {
    let live = true;
    const load = () => request<MarketSession>('/api/market/session').then(d => { if (live) setSession(d); }, () => { if (live) setSession(null); });
    void load();
    const timer = setInterval(load, 60_000);
    return () => { live = false; clearInterval(timer); };
  }, []);
  const { phase, label, title } = sessionLabel(session);
  return <span className={`session-chip session-${phase}`} role="status" title={title} aria-label={title}>
    <i aria-hidden="true" />{label}</span>;
}

/** Read-only list of optional service features from /api/capabilities. */
export function ServiceCapabilities() {
  const { data, loading } = useFolioJson<Capabilities>('/api/capabilities');
  const rows = capabilityRows(data);
  return <section className="panel service-caps" aria-label="Service capabilities">
    <div className="panel-heading"><div><h2>Service capabilities</h2>
      <p>Optional pieces this Folio service has{data?.version ? ` · version ${data.version}` : ''}.</p></div></div>
    {loading ? <p className="insight-empty" role="status">Checking the service…</p>
      : !data ? <p className="insight-empty">The service could not be reached, so capabilities are unknown.</p>
        : !rows.length ? <p className="insight-empty">The service reported no optional features.</p>
          : <ul className="service-caps-list">{rows.map(r => <li key={r.id}>
            <strong>{r.name}</strong>
            <span className={r.available ? 'service-cap-on' : 'service-cap-off'}>{r.available ? 'Available' : 'Not available'}</span>
            {r.detail && <small>{r.detail}</small>}</li>)}</ul>}
  </section>;
}
