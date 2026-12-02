import { useState } from 'react';
import { request } from './api';
import { serviceDetailRows, type ServiceDetailsData } from './serviceDetailsLogic';
import './service-details.css';

/** Read-only facts about the private service, fetched only when the owner asks. */
export default function ServiceDetails({ timezone }: { timezone: string }) {
  const [details, setDetails] = useState<ServiceDetailsData | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function load() {
    setBusy(true); setError('');
    try { setDetails(await request<ServiceDetailsData>('/api/health/details')); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  return <section className="panel settings-panel service-details">
    <div className="panel-heading"><div><h2>Service details</h2><p>Size, record counts and the newest saved data on your private service. Read-only.</p></div>
      <button type="button" className="button secondary" disabled={busy} onClick={() => void load()}>{busy ? 'Checking…' : details ? 'Refresh' : 'Check service'}</button></div>
    {error && <p className="form-error" role="alert">{error}</p>}
    {details && <dl className="service-details-grid">{serviceDetailRows(details, timezone).map(([label, value]) => <div key={label}><dt>{label}</dt><dd className={value === 'not recorded' ? 'muted' : undefined}>{value}</dd></div>)}</dl>}
  </section>;
}
