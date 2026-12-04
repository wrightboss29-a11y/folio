import { useState } from 'react';
import { request } from './api';
import { copyText } from './clipboard';
import { useFolioJson } from './useFolioJson';
import { MOVER_WINDOWS, backupCheckText, diagnosticsText, moversView, weekView, type BackupCheckData, type MoverWindow, type MoversData, type WeekData } from './roundTwoLogic';
import SymbolLink, { type CompanyLink } from './SymbolLink';
import './round-two-panels.css';

function MoverList({ title, rows }: { title: string; rows: NonNullable<ReturnType<typeof moversView>>['gainers'] }) {
  return <div className="r2-mover-col"><h3>{title}</h3>
    {!rows.length ? <p className="insight-empty">—</p> : <ul>{rows.map(r => <li key={r.symbol}>
      <strong>{r.symbol}</strong><span className="r2-mover-name">{r.name}</span><b>{r.percent}</b><span className="r2-mover-last">{r.last}</span></li>)}</ul>}</div>;
}

export function WatchlistMovers() {
  const [win, setWin] = useState<MoverWindow>('1d');
  const { data, loading } = useFolioJson<MoversData>(`/api/watchlist/movers?window=${win}`);
  const view = moversView(data);
  const long = MOVER_WINDOWS.find(w => w.id === win)!.long;
  // Radio-group keyboard model: arrows move the selection and focus (roving tabindex).
  const move = (el: HTMLElement, dir: number) => {
    const i = (MOVER_WINDOWS.findIndex(w => w.id === win) + dir + MOVER_WINDOWS.length) % MOVER_WINDOWS.length;
    setWin(MOVER_WINDOWS[i].id);
    (el.querySelectorAll('button')[i] as HTMLElement | undefined)?.focus();
  };
  return <section className="market-screen-box r2-card" aria-label="Movers">
    <header><h2>Movers</h2>
      <div className="r2-seg" role="radiogroup" aria-label="Movers window"
        onKeyDown={e => {
          const dir = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0;
          if (dir) { e.preventDefault(); move(e.currentTarget, dir); }
        }}>
        {MOVER_WINDOWS.map(w => <button type="button" key={w.id} role="radio" aria-checked={win === w.id} aria-label={`Movers over ${w.long}`} tabIndex={win === w.id ? 0 : -1} onClick={() => setWin(w.id)}>{w.label}</button>)}
      </div></header>
    {loading ? <p className="insight-empty" role="status">Loading movers…</p>
      : !view ? <p className="insight-empty">Movers are unavailable right now.</p>
        : <><div className="r2-movers" role="group" aria-label={`Gainers and losers over ${long}`}><MoverList title="Gainers" rows={view.gainers} /><MoverList title="Losers" rows={view.losers} /></div>
          {view.note && <p className="insight-note">{view.note}.</p>}</>}
  </section>;
}

export function WeekAhead({ link }: { link?: CompanyLink }) {
  const { data, loading } = useFolioJson<WeekData>('/api/calendar/week');
  const view = weekView(data);
  return <section className="panel insight-panel r2-week" aria-label="Week ahead">
    <div className="insight-head"><div><h2>Week ahead{view ? ` · ${view.total} saved event${view.total === 1 ? '' : 's'}` : ''}</h2><p>Saved events for the next seven days.</p></div></div>
    {loading ? <p className="insight-empty" role="status">Loading the week…</p>
      : !view || !view.days.length ? <p className="insight-empty">The week ahead is unavailable right now.</p>
        : <ul className="r2-days">{view.days.map(d => <li key={d.date}>
          <div className="r2-day"><strong>{d.weekday || '—'}</strong><span>{d.label}</span></div>
          {d.events.length ? <div className="r2-chips">{d.events.map((e, i) => <span key={i} className="r2-chip" title={[e.title, e.kind].filter(Boolean).join(' · ')}><SymbolLink symbol={e.symbol} link={link}/>{e.kind ? <i>{e.kind}</i> : null}</span>)}</div>
            : <span className="r2-none">Nothing saved</span>}</li>)}</ul>}
  </section>;
}

export function CopyDiagnostics() {
  const [status, setStatus] = useState('');
  const [fallback, setFallback] = useState('');
  const copy = async () => {
    setStatus(''); setFallback('');
    let text: string | null = null;
    try { text = diagnosticsText(await request('/api/diagnostics')); } catch { text = null; }
    if (!text) { setStatus('Diagnostics are unavailable right now.'); return; }
    if (await copyText(text)) setStatus('Copied'); else { setFallback(text); setStatus('Copy was blocked. Select the text below and copy it yourself.'); }
  };
  return <section className="panel settings-panel insight-panel" aria-label="Diagnostics">
    <div className="panel-heading"><h2>Diagnostics</h2></div>
    <div className="settings-body">
      <button type="button" className="button secondary" onClick={() => void copy()}>Copy diagnostics</button>
      <span className="r2-status" role="status">{status && ` ${status}`}</span>
      <p className="form-note">Contains counts and versions only, no keys or notes.</p>
      {fallback && <textarea className="r2-fallback" readOnly rows={8} value={fallback} aria-label="Diagnostics text" onFocus={e => e.currentTarget.select()} />}
    </div>
  </section>;
}

export function BackupCheck({ name }: { name: string }) {
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const check = async () => {
    setBusy(true);
    try { setText(backupCheckText(await request<BackupCheckData>(`/api/backups/${encodeURIComponent(name)}/check`))); }
    catch { setText(backupCheckText(null)); } finally { setBusy(false); }
  };
  return <span className="r2-check"><button type="button" className="text-button" disabled={busy} aria-label={`Check backup ${name}`} onClick={() => void check()}>{busy ? 'Checking…' : 'Check'}</button>
    <small role="status">{text}</small></span>;
}
