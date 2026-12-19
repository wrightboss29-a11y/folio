import { useState } from 'react';
import { request } from './api';
import { useFolioJson } from './useFolioJson';
import { cooldownRows, digestView, DIGEST_RANGES, freshnessRows, type CooldownData, type CooldownRow, type DigestData, type FreshnessData, type HealthData } from './alertsHealthLogic';
import './insight-panels.css';
import './alerts-health-panels.css';

export function AlertDigest() {
  const [days, setDays] = useState<number>(7);
  const { data, loading } = useFolioJson<DigestData>(`/api/alerts/digest?days=${days}`);
  const rows = digestView(data);
  return <section className="panel insight-panel ah-panel" aria-label="Alert digest">
    <div className="insight-head"><div><h2>Alert digest</h2><p>Saved alerts per day, by kind{data?.timezone ? ` · ${data.timezone}` : ''}.</p></div>
      <div className="ah-range" role="group" aria-label="Digest range">{DIGEST_RANGES.map(n =>
        <button type="button" key={n} className="button secondary" aria-pressed={days === n} onClick={() => setDays(n)}>{n} days</button>)}</div></div>
    {loading ? <p className="insight-empty" role="status">Loading digest…</p>
      : !rows ? <p className="insight-empty">The alert digest is unavailable right now.</p>
        : <>
          <p className="insight-empty">{data?.total ?? 0} alert{data?.total === 1 ? '' : 's'} in the last {days} days.</p>
          <ul className="ah-days">{rows.map(d => <li key={d.date}>
            <details>
              <summary><strong>{d.date}</strong><span>{d.total} alert{d.total === 1 ? '' : 's'}{d.unread ? ` · ${d.unread} unread` : ''}</span></summary>
              {d.kinds.length ? <ul className="ah-kinds">{d.kinds.map(k => <li key={k.kind}><span>{k.label}</span><b>{k.count}</b></li>)}</ul>
                : <p className="insight-empty">No saved alerts this day.</p>}
            </details>
          </li>)}</ul>
          {data?.truncated && <p className="insight-note">Only the first 50,000 alerts in this range were counted.</p>}
        </>}
  </section>;
}

function CooldownItem({ row }: { row: CooldownRow }) {
  const [hours, setHours] = useState(String(row.hours));
  const [saved, setSaved] = useState(row.hours);
  const [status, setStatus] = useState<{ error: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const id = `ah-cd-${row.kind}`;
  const save = async () => {
    setBusy(true);
    try {
      // The service validates (number, 0 to 720); its message is shown as-is.
      const r = await request<{ hours: number }>('/api/alert-cooldowns', { kind: row.kind, hours: hours.trim() });
      setSaved(r.hours); setHours(String(r.hours));
      setStatus({ error: false, text: r.hours ? 'Saved.' : 'Cooldown removed.' });
    } catch (e) { setStatus({ error: true, text: e instanceof Error ? e.message : 'Could not save.' }); }
    setBusy(false);
  };
  return <li>
    <label htmlFor={id}>{row.label}</label>
    <form className="ah-cd-form" onSubmit={e => { e.preventDefault(); void save(); }}>
      <input id={id} type="number" inputMode="decimal" min={0} max={720} step="any" value={hours} aria-invalid={status?.error || undefined}
        aria-describedby={status ? id + '-msg' : undefined} onChange={e => { setHours(e.target.value); setStatus(null); }} />
      <span>hours</span>
      <button type="submit" className="button secondary" disabled={busy || hours === String(saved)}>Save</button>
    </form>
    {status?.error ? <small id={id + '-msg'} className="ah-error" role="alert">{status.text}</small>
      : <small id={id + '-msg'} className="ah-ok" role="status">{status?.text}</small>}
  </li>;
}

export function AlertCooldowns() {
  const { data, loading } = useFolioJson<CooldownData>('/api/alert-cooldowns');
  const rows = cooldownRows(data);
  return <section className="panel settings-panel insight-panel ah-panel" aria-label="Alert cooldowns">
    <div className="insight-head"><div><h2>Alert cooldowns</h2>
      <p>A cooldown stops repeat alerts of that kind for the same ticker within the window. 0 means no cooldown; the most is 720 hours. It applies to alerts Folio creates itself.</p></div></div>
    {loading ? <p className="insight-empty" role="status">Loading cooldowns…</p>
      : !rows ? <p className="insight-empty">Alert cooldowns are unavailable right now.</p>
        : <ul className="ah-cooldowns">{rows.map(r => <CooldownItem key={r.kind} row={r} />)}</ul>}
  </section>;
}

const STATES = new Set(['healthy', 'running', 'waiting', 'paused', 'degraded', 'stale', 'failing']);

export function SourceHealth() {
  const health = useFolioJson<HealthData>('/api/sources/health');
  const fresh = useFolioJson<FreshnessData>('/api/freshness');
  const sources = Array.isArray(health.data?.sources) ? health.data.sources : null;
  const ages = freshnessRows(fresh.data);
  return <section className="panel settings-panel insight-panel ah-panel" aria-label="Source health">
    <div className="insight-head"><div><h2>Source health</h2><p>Each source's last check, and how old each kind of saved data is.</p></div></div>
    <h3 className="ah-sub">Sources</h3>
    {health.loading ? <p className="insight-empty" role="status">Loading sources…</p>
      : !sources ? <p className="insight-empty">Source status is unknown: the service did not answer.</p>
        : !sources.length ? <p className="insight-empty">No sources are set up yet.</p>
          : <ul className="ah-sources">{sources.map(s => <li key={s.id}>
            <strong>{s.label || s.id}</strong>
            <span className={`ah-state ah-${STATES.has(s.state) ? s.state : 'unknown'}`}>{s.state || 'unknown'}</span>
            <small>{s.reason || 'No reason given.'}</small>
          </li>)}</ul>}
    {health.data?.truncated && <p className="insight-note">Only the first 300 sources are listed.</p>}
    <h3 className="ah-sub">Data freshness</h3>
    {fresh.loading ? <p className="insight-empty" role="status">Loading freshness…</p>
      : !ages ? <p className="insight-empty">Data age is unknown: the service did not answer.</p>
        : <ul className="ah-sources">{ages.map(r => <li key={r.label}>
          <strong>{r.label}</strong>
          <span className={`ah-state ah-${r.age === 'unknown' ? 'unknown' : 'age'}`}>{r.age}</span>
          <small>{r.detail}</small>
        </li>)}</ul>}
  </section>;
}
