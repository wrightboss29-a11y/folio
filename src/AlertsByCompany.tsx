import { useEffect, useState } from 'react';
import { request } from './api';
import type { Alert } from './types';
import { ALERTS_CAP, tallyByCompany } from './alertsByCompanyLogic';
import './alerts-by-company.css';

export default function AlertsByCompany({ alerts, timezone, onCompany }: { alerts: Alert[]; timezone: string; onCompany: (symbol: string) => void }) {
  const { rows, shown, noSymbol, oldest } = tallyByCompany(alerts, timezone);
  // null = the service has no mute endpoint (older service) or it could not be read: the buttons stay hidden rather than guess.
  const [muted, setMuted] = useState<string[] | null>(null);
  const [msg, setMsg] = useState('');
  useEffect(() => {
    let live = true;
    request<{ mutes: { symbol: string }[] }>('/api/alert-mutes').then(d => live && setMuted(d.mutes.map(m => m.symbol)), () => live && setMuted(null));
    return () => { live = false; };
  }, []);
  const mute = async (symbol: string, on: boolean) => {
    try {
      await request('/api/alert-mutes', { symbol, muted: on });
      setMuted(m => (on ? [...(m || []), symbol] : (m || []).filter(s => s !== symbol)).sort());
      setMsg('');
    } catch (e) { setMsg(String((e as Error)?.message || e)); }
  };
  const isMuted = (s: string) => !!muted?.includes(s);
  return <section className="panel abc-panel" aria-label="Alerts by company">
    <h2>Alerts by company</h2>
    {!shown ? <p className="abc-note">No saved alerts yet</p> : <>
      <p className="abc-note">Counts come from your latest {ALERTS_CAP} saved alerts ({shown} shown{oldest ? `, oldest ${oldest}` : ''}).{noSymbol ? ` ${noSymbol} without a company are not listed.` : ''}</p>
      {rows.length ? <div className="abc-scroll ux-scroll" tabIndex={0} role="region" aria-label="Companies with the most saved alerts">
        <table className="abc-table">
          <thead><tr><th scope="col">Company</th><th scope="col">Alerts</th><th scope="col">Unread</th><th scope="col">Latest</th>{muted && <th scope="col">Alerts</th>}</tr></thead>
          <tbody>{rows.map(r => <tr key={r.symbol}>
            <th scope="row"><button type="button" className="abc-link" onClick={() => onCompany(r.symbol)}>{r.symbol}</button></th>
            <td>{r.total}</td><td>{r.unread}</td><td>{r.last ?? '—'}</td>
            {muted && <td><button type="button" className="abc-mute" aria-pressed={isMuted(r.symbol)} aria-label={`${isMuted(r.symbol) ? 'Unmute' : 'Mute'} ${r.symbol}`} onClick={() => mute(r.symbol, !isMuted(r.symbol))}>{isMuted(r.symbol) ? 'Unmute' : 'Mute'}</button></td>}</tr>)}</tbody>
        </table></div> : <p className="abc-note">None of these alerts are tied to a company.</p>}
    </>}
    {muted && <div className="abc-muted">
      <p className="abc-note">{muted.length ? 'Muted: Folio creates no new alerts for these companies. Alerts already saved stay.' : 'Muting a company stops new alerts for it; alerts already saved stay.'}</p>
      {muted.length > 0 && <ul className="abc-chips">{muted.map(s => <li key={s}>{s} <button type="button" className="abc-mute" aria-label={`Unmute ${s}`} onClick={() => mute(s, false)}>Unmute</button></li>)}</ul>}
      {msg && <p className="abc-note" role="status">{msg}</p>}
    </div>}
  </section>;
}
