import { useState } from 'react';
import { request } from './api';
import { useFolioJson } from './useFolioJson';
import type { Alert } from './types';
import { SNOOZE_PRESETS, snoozeHours, type SnoozePreset } from './alertTools';
import { kindLabel } from './alertsHealthLogic';
import { dayInZone } from './alertsByCompanyLogic';
import { WEEKDAYS, durationText, isB5Alerts, snoozeTargets, unreadAge, whenAlertsArrive, type B5Alerts as Data } from './b5-alerts-logic';
import './b5-alerts.css';

function Bars({ label, names, counts }: { label: string; names: string[]; counts: number[] }) {
  const max = Math.max(1, ...counts);
  const summary = `${label}: ` + counts.map((n, i) => `${names[i]} ${n}`).join(', ');
  return <div className="b5a-bars" role="img" aria-label={summary}>
    {counts.map((n, i) => <span key={names[i]} title={`${names[i]}: ${n}`}><i style={{ height: `${n ? Math.max(6, n / max * 100) : 0}%` }}/><small>{names[i]}</small></span>)}
  </div>;
}

/** Snooze every unread alert for one ticker, using the same snooze action and lengths as the inbox. */
function SnoozeTicker({ alerts, onChanged }: { alerts: Alert[]; onChanged?: () => void }) {
  const targets = snoozeTargets(alerts, Date.now());
  const [symbol, setSymbol] = useState(''), [preset, setPreset] = useState<SnoozePreset>('hour'), [busy, setBusy] = useState(false), [status, setStatus] = useState('');
  const chosen = targets.find(t => t.symbol === symbol);
  if (!targets.length) return <p className="b5a-note">No unread alerts to snooze.</p>;
  const run = async () => {
    if (!chosen) return;
    setBusy(true); setStatus('');
    try {
      await request('/api/alerts/action', { action: 'snooze', ids: chosen.ids, hours: snoozeHours(preset) });
      setStatus(`Snoozed ${chosen.ids.length} ${chosen.symbol} alert${chosen.ids.length === 1 ? '' : 's'}.`);
      onChanged?.();
    } catch (e) { setStatus((e as Error).message); } finally { setBusy(false); }
  };
  return <div className="b5a-snooze">
    <label>Ticker<select value={symbol} onChange={e => setSymbol(e.target.value)}><option value="">Choose</option>{targets.map(t => <option key={t.symbol} value={t.symbol}>{t.symbol} · {t.ids.length} unread</option>)}</select></label>
    <label>For<select value={preset} onChange={e => setPreset(e.target.value as SnoozePreset)}>{SNOOZE_PRESETS.map(p => <option key={p.value} value={p.value}>{p.label}</option>)}</select></label>
    <button type="button" className="button secondary" disabled={busy || !chosen} onClick={() => void run()}>Snooze all for this ticker</button>
    {status && <p className="b5a-note" role="status">{status}</p>}
  </div>;
}

export default function B5Alerts({ alerts, timezone, onChanged }: { alerts: Alert[]; timezone: string; onChanged?: () => void }) {
  const [revision, setRevision] = useState(0);
  const { data, loading } = useFolioJson<Data>('/api/alerts/b5', revision);
  if (loading || !isB5Alerts(data)) return null; // an older service: the hub stays hidden
  const when = whenAlertsArrive(data.created, timezone), now = Date.now();
  return <section className="panel b5a" aria-labelledby="b5a-title">
    <h2 id="b5a-title">Alert patterns</h2>
    <dl className="b5a-figures">
      <div><dt>Unread now (not snoozed)</dt><dd>{data.unread.count}</dd></div>
      <div><dt>Oldest unread waiting</dt><dd>{data.unread.count ? unreadAge(data.unread.oldest_at, now) : '—'}</dd></div>
      <div><dt>Typical time to read ({data.read_minutes.count} read)</dt><dd>{durationText(data.read_minutes.median)}</dd></div>
    </dl>
    <h3>When alerts arrive, last {data.days} days ({timezone})</h3>
    {data.created.length ? <>
      <Bars label="Alerts by hour" names={when.hours.map((_, h) => h % 6 === 0 ? String(h).padStart(2, '0') : '')} counts={when.hours}/>
      <Bars label="Alerts by weekday" names={WEEKDAYS} counts={when.weekdays}/>
      {data.created.length >= 5000 && <p className="b5a-note">Counts the newest 5000 alerts in the period.</p>}
    </> : <p className="b5a-note">No alerts in the last {data.days} days.</p>}
    <h3>Most repeated ticker and type</h3>
    {data.repeats.length ? <ul className="b5a-list">{data.repeats.map(r => <li key={r.symbol + r.kind}><strong>{r.symbol}</strong> · {kindLabel(r.kind)} · {r.count} alerts · latest {dayInZone(r.latest_at, timezone) ?? '—'}</li>)}</ul>
      : <p className="b5a-note">No ticker had the same type of alert 3 or more times.</p>}
    <h3>Rules with no linked alert in {data.days} days</h3>
    {data.quiet_rules == null ? <p className="b5a-note">No alerts are linked to rules yet, so this cannot be shown.</p>
      : data.quiet_rules.length ? <ul className="b5a-list">{data.quiet_rules.map(r => <li key={r.id}>{r.text}</li>)}</ul> : <p className="b5a-note">Every active rule has a linked alert in this period.</p>}
    <h3>Snooze a ticker’s unread alerts</h3>
    <SnoozeTicker alerts={alerts} onChanged={() => { setRevision(r => r + 1); onChanged?.(); }}/>
    <p className="b5a-note">{data.note}</p>
  </section>;
}
