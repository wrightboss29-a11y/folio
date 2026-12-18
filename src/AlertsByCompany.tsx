import { useEffect, useState } from 'react';
import { request } from './api';
import type { Alert } from './types';
import { ALERTS_CAP, dayInZone, tallyByCompany } from './alertsByCompanyLogic';
import './alerts-by-company.css';

export default function AlertsByCompany({ alerts, timezone, onCompany }: { alerts: Alert[]; timezone: string; onCompany: (symbol: string) => void }) {
  const { rows, shown, noSymbol, oldest } = tallyByCompany(alerts, timezone);
  // null = the service has no mute endpoint (older service) or it could not be read: the buttons stay hidden rather than guess.
  const [mutes, setMutes] = useState<{ symbol: string; until: string | null }[] | null>(null);
  const [days, setDays] = useState('');
  const [msg, setMsg] = useState('');
  useEffect(() => {
    let live = true;
    request<{ mutes: { symbol: string; until?: string | null }[] }>('/api/alert-mutes').then(d => live && setMutes(d.mutes.map(m => ({ symbol: m.symbol, until: m.until ?? null }))), () => live && setMutes(null));
    return () => { live = false; };
  }, []);
  const mute = async (symbol: string, on: boolean) => {
    try {
      const r = await request<{ until?: string | null }>('/api/alert-mutes', { symbol, muted: on, ...(on && days ? { days: Number(days) } : {}) });
      setMutes(m => [...(m || []).filter(x => x.symbol !== symbol), ...(on ? [{ symbol, until: r.until ?? null }] : [])].sort((a, b) => a.symbol.localeCompare(b.symbol)));
      setMsg('');
    } catch (e) { setMsg(String((e as Error)?.message || e)); }
  };
  const muted = mutes && mutes.map(m => m.symbol);
  const isMuted = (s: string) => !!muted?.includes(s);
  return <section className="panel abc-panel" aria-label="Alerts by company">
    <h2>Alerts by company</h2>
    {!shown ? <p className="abc-note">No saved alerts yet</p> : <>
      <p className="abc-note">Counts come from your latest {ALERTS_CAP} saved alerts ({shown} shown{oldest ? `, oldest ${oldest}` : ''}).{noSymbol ? ` ${noSymbol} ${noSymbol === 1 ? 'alert' : 'alerts'} without a company ${noSymbol === 1 ? 'is' : 'are'} not listed.` : ''}</p>
      {rows.length ? <div className="abc-scroll ux-scroll" tabIndex={0} role="region" aria-label="Companies with the most saved alerts">
        <table className="abc-table">
          <thead><tr><th scope="col">Company</th><th scope="col">Alerts</th><th scope="col">Unread</th><th scope="col">Latest</th>{muted && <th scope="col">Mute</th>}</tr></thead>
          <tbody>{rows.map(r => <tr key={r.symbol}>
            <th scope="row"><button type="button" className="abc-link" onClick={() => onCompany(r.symbol)}>{r.symbol}</button></th>
            <td>{r.total}</td><td>{r.unread}</td><td>{r.last ?? '—'}</td>
            {muted && <td><button type="button" className="abc-mute" aria-pressed={isMuted(r.symbol)} aria-label={`${isMuted(r.symbol) ? 'Unmute' : 'Mute'} ${r.symbol}`} onClick={() => mute(r.symbol, !isMuted(r.symbol))}>{isMuted(r.symbol) ? 'Unmute' : 'Mute'}</button></td>}</tr>)}</tbody>
        </table></div> : <p className="abc-note">None of these alerts are tied to a company.</p>}
    </>}
    {mutes && <div className="abc-muted">
      <label className="abc-note">Mute for <select value={days} onChange={e => setDays(e.target.value)} aria-label="How long to mute a company"><option value="">until I unmute</option><option value="1">1 day</option><option value="7">7 days</option><option value="30">30 days</option></select></label>
      <p className="abc-note">{mutes.length ? 'Muted: Folio creates no new alerts for these companies. Alerts already saved stay.' : 'Muting a company stops new alerts for it; alerts already saved stay.'}</p>
      {mutes.length > 0 && <ul className="abc-chips">{mutes.map(m => <li key={m.symbol}>{m.symbol}{m.until ? ` until ${dayInZone(m.until, timezone) ?? '—'}` : ''} <button type="button" className="abc-mute" aria-label={`Unmute ${m.symbol}`} onClick={() => mute(m.symbol, false)}>Unmute</button></li>)}</ul>}
      {msg && <p className="abc-note" role="status">{msg}</p>}
    </div>}
  </section>;
}
