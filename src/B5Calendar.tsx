import { useMemo, useState } from 'react';
import { useFolioJson } from './useFolioJson';
import { calendarDateKey, dateKeyInTimeZone, formatEventDate } from './calendar';
import { countdownLabel, daysUntil } from './eventCountdownLogic';
import { copyText } from './clipboard';
import { downloadFile } from './B5Research';
import { agendaDays, agendaText, eventsCsv } from './b5-calendar-logic';
import { safeHttpUrl } from './b5-research-logic';
import type { EventItem } from './types';
import './b5-research.css';

type EarningsRow = { id: string; symbol: string; title: string; url: string; occurs_at: string; source: string };
type Company = { symbol: string; name: string; held: boolean; next: EarningsRow | null; past: EarningsRow[] };

const asEvent = (row: EarningsRow): EventItem => ({ ...row, kind: 'earnings', published_at: row.occurs_at, summary: '' } as EventItem);
const Loading = () => <p className="b5-empty" role="status">Loading…</p>;

function EarningsAhead({ timezone, onCompany }: { timezone: string; onCompany?: (s: string) => void }) {
  const { data, loading } = useFolioJson<{ companies: Company[]; without_dates: string[] }>('/api/b5/earnings');
  const [heldOnly, setHeldOnly] = useState(true);
  const now = new Date();
  const rows = (data?.companies ?? []).filter(c => c.next && (!heldOnly || c.held));
  const past = (data?.companies ?? []).filter(c => c.past.length && (!heldOnly || c.held));
  const open = (s: string) => onCompany ? <button type="button" className="text-button b5-symbol" onClick={() => onCompany(s)}>{s}</button> : <strong className="b5-symbol">{s}</strong>;
  const when = (row: EarningsRow) => formatEventDate(asEvent(row), new Date(row.occurs_at), timezone);
  const dayKey = (row: EarningsRow) => /^\d{4}-\d{2}-\d{2}$/.test(row.occurs_at) ? row.occurs_at : undefined;
  return <>
    <section className="panel b5-panel" aria-labelledby="b5-earnings">
      <h2 id="b5-earnings">Earnings countdown</h2>
      <p>Next saved earnings date for each company. Only dates a source confirmed are listed; a missing date does not mean nothing is scheduled.</p>
      <label className="b5-check"><input type="checkbox" checked={heldOnly} onChange={event => setHeldOnly(event.target.checked)}/> Holdings only</label>
      {loading ? <Loading/> : !data ? <p className="b5-empty">Saved earnings dates are unavailable right now.</p> : !rows.length ? <p className="b5-empty">No saved upcoming earnings date for {heldOnly ? 'your holdings' : 'watched companies'}.</p> :
        <ul className="b5-list">{rows.map(c => { const row = c.next!; const days = daysUntil(row.occurs_at, now, timezone, dayKey(row)); const href = safeHttpUrl(row.url);
          return <li key={c.symbol}>{open(c.symbol)} <span className="b5-count">{countdownLabel(row.occurs_at, now, timezone, dayKey(row)) || (days != null && days > 0 ? `In ${days} days` : '—')}</span>
            <small>{when(row)} · {href ? <a href={href} target="_blank" rel="noreferrer">{row.source}</a> : row.source}</small></li>; })}</ul>}
      {heldOnly && !!data?.without_dates.length && <p><small>Holdings with no saved earnings date: {data.without_dates.join(', ')}.</small></p>}
    </section>
    <section className="panel b5-panel" aria-labelledby="b5-past-earnings">
      <h2 id="b5-past-earnings">Past saved earnings dates</h2>
      <p>Earlier earnings dates Folio saved, newest first (up to eight per company). Older dates may be missing if no source was connected then.</p>
      {loading ? <Loading/> : !data ? <p className="b5-empty">Saved earnings dates are unavailable right now.</p> : !past.length ? <p className="b5-empty">No past earnings dates are saved{heldOnly ? ' for your holdings' : ''}.</p> :
        <ul className="b5-list">{past.map(c => <li key={c.symbol}>{open(c.symbol)} <small>{c.past.map(when).join(' · ')}</small></li>)}</ul>}
    </section>
  </>;
}

function WeekAhead({ timezone }: { timezone: string }) {
  const [days, setDays] = useState(7);
  const { data, loading } = useFolioJson<{ events: (EventItem & { held: boolean })[] }>(`/api/b5/upcoming?days=${days}`);
  const [heldOnly, setHeldOnly] = useState(false);
  const [status, setStatus] = useState('');
  const todayKey = dateKeyInTimeZone(new Date(), timezone);
  const groups = useMemo(() => agendaDays((data?.events ?? []).filter(e => !heldOnly || e.held), todayKey, days - 1, timezone), [data, heldOnly, todayKey, days, timezone]);
  const shown = groups.flatMap(g => g.events);
  async function copy() { setStatus(await copyText(agendaText(groups, timezone)) ? 'Agenda copied as plain text.' : 'This browser blocked the clipboard.'); }
  return <section className="panel b5-panel" aria-labelledby="b5-week">
    <h2 id="b5-week">Agenda ahead</h2>
    <div className="b5-row">
      <label>Window <select value={days} onChange={event => setDays(Number(event.target.value))}><option value={7}>Next 7 days</option><option value={14}>Next 14 days</option><option value={30}>Next 30 days</option></select></label>
      <label className="b5-check"><input type="checkbox" checked={heldOnly} onChange={event => setHeldOnly(event.target.checked)}/> Holdings only</label>
      <button type="button" className="button secondary" disabled={!shown.length} onClick={() => void copy()}>Copy as text</button>
      <button type="button" className="button secondary" disabled={!shown.length} onClick={() => downloadFile(`folio-agenda-${calendarDateKey(new Date())}.csv`, eventsCsv(shown, timezone), 'text/csv;charset=utf-8')}>Export CSV</button>
    </div>
    {status && <p role="status">{status}</p>}
    {loading ? <Loading/> : !data ? <p className="b5-empty">Saved dates are unavailable right now.</p> : !groups.length ? <p className="b5-empty">No saved dated events in this window.</p> :
      <ol className="b5-agenda">{groups.map(g => <li key={g.day}><h3>{new Date(`${g.day}T12:00:00`).toLocaleDateString('en-US', { weekday: 'long', month: 'short', day: 'numeric' })}</h3>
        <ul className="b5-list">{g.events.map(e => <li key={e.id}><strong className="b5-symbol">{e.symbol === 'MACRO' ? 'U.S. data' : e.symbol}</strong> {e.title}<small>{formatEventDate(e, new Date(e.occurs_at!), timezone)} · {e.source}</small></li>)}</ul></li>)}</ol>}
  </section>;
}

/** Batch 5 calendar hub: earnings countdown and history, agenda copy and CSV export, all from saved dates. */
export default function B5Calendar({ timezone = 'America/New_York', onCompany }: { timezone?: string; onCompany?: (symbol: string) => void }) {
  return <div className="b5-hub">
    <EarningsAhead timezone={timezone} onCompany={onCompany}/>
    <WeekAhead timezone={timezone}/>
  </div>;
}
