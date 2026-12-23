import { useEffect, useRef, useState, type FormEvent } from 'react';
import { RotateCcw } from 'lucide-react';
import { request } from './api';
import { safePublisherUrl } from './publisherArticle';
import { appendPage, cleanTicker, eventHistoryPath, fmtCost, fmtDay, fmtQuantity, readEventPage, readRemoved, type HistoryCursor, type HistoryEvent, type RemovedHolding } from './historyPanelsLogic';
import './insight-panels.css';
import './round-five-panels.css';
import './history-panels.css';

/** Recently removed holdings with a per-row Restore (POST /api/positions/restore). */
export function RemovedHoldings({ onChanged }: { onChanged?: () => void | Promise<void> }) {
  const [rows, setRows] = useState<RemovedHolding[] | null | undefined>(undefined);
  const [busy, setBusy] = useState('');
  const [status, setStatus] = useState('');
  const load = () => request('/api/positions/removed').then(d => setRows(readRemoved(d)), () => setRows(null));
  useEffect(() => { void load(); }, []);
  const restore = async (symbol: string) => {
    setBusy(symbol); setStatus('');
    try {
      await request('/api/positions/restore', { symbol });
      setStatus(`Restored ${symbol}.`);
      await onChanged?.();
    } catch (e) { setStatus((e as Error).message || 'Restore is unavailable right now.'); }
    await load(); setBusy('');
  };
  if (rows !== undefined && rows !== null && !rows.length && !status) return null; // nothing to undo: stay out of the way
  return <section className="panel insight-panel hp-removed" aria-label="Recently removed holdings">
    <div className="insight-head"><div><h2>Recently removed holdings</h2><p>Undo a removal with the quantity and average cost it had when removed.</p></div></div>
    {rows === undefined ? <p className="insight-empty" role="status">Loading removed holdings…</p>
      : rows === null ? <p className="insight-empty">Removed holdings are unavailable right now.</p>
        : !rows.length ? <p className="insight-empty">No removed holdings to restore.</p>
          : <ul className="r5-list">{rows.map(r => <li key={r.symbol}><strong>{r.symbol}</strong>
            <span>{fmtQuantity(r.quantity)} shares · avg cost {fmtCost(r.avg_cost)} · removed {fmtDay(r.removed_at)}</span>
            <button type="button" className="button secondary r5-row-action" disabled={!!busy} aria-label={`Restore ${r.symbol}`} onClick={() => void restore(r.symbol)}><RotateCcw size={14} />{busy === r.symbol ? 'Restoring…' : 'Restore'}</button></li>)}</ul>}
    <p className="r5-summary hp-status" role="status">{status}</p>
  </section>;
}

/** Saved undated company updates (headlines, filings), newest first, paged by the service cursor. */
export function EventHistory({ timezone }: { timezone?: string } = {}) {
  const [symbol, setSymbol] = useState('');
  const [draft, setDraft] = useState('');
  const [events, setEvents] = useState<HistoryEvent[]>([]);
  const [cursor, setCursor] = useState<HistoryCursor | null>(null);
  const [state, setState] = useState<'loading' | 'ready' | 'more' | 'error'>('loading');
  const [error, setError] = useState('');
  const [inputError, setInputError] = useState('');
  const seq = useRef(0);
  const fetchPage = async (sym: string, from: HistoryCursor | null) => {
    const mine = ++seq.current; // a later filter change wins over a slower earlier reply
    setState(from ? 'more' : 'loading'); setError('');
    try {
      const page = readEventPage(await request(eventHistoryPath(sym, from)));
      if (mine !== seq.current) return;
      if (!page) throw new Error('Saved event history is unavailable right now.');
      setEvents(shown => from ? appendPage(shown, page.events) : page.events);
      setCursor(page.next); setState('ready');
    } catch (e) {
      if (mine !== seq.current) return;
      if (!from) setEvents([]);
      setError((e as Error).message || 'Saved event history is unavailable right now.'); setState('error');
    }
  };
  useEffect(() => { void fetchPage(symbol, null); }, [symbol]); // eslint-disable-line react-hooks/exhaustive-deps
  const apply = (e: FormEvent) => {
    e.preventDefault();
    const t = cleanTicker(draft);
    if (t === null) { setInputError('Enter a ticker such as AAPL or BRK.B.'); return; }
    setInputError(''); setDraft(t);
    if (t === symbol) void fetchPage(t, null); else setSymbol(t);
  };
  const clear = () => { setDraft(''); setInputError(''); setSymbol(''); };
  return <section className="panel insight-panel hp-events" aria-label="Saved event history">
    <div className="insight-head"><div><h2>Saved event history</h2><p>Older headlines and filings Folio has saved, newest first.</p></div>
      <form className="hp-filter" role="search" onSubmit={apply}>
        <input aria-label="Filter history by ticker" aria-invalid={!!inputError} aria-describedby={inputError ? 'hp-filter-error' : undefined} placeholder="Ticker" value={draft} maxLength={32} onChange={e => setDraft(e.target.value)} />
        <button type="submit" className="button secondary">Filter</button>
        {symbol && <button type="button" className="button secondary" onClick={clear}>Show all</button>}
      </form></div>
    {inputError && <p id="hp-filter-error" className="hp-error" role="alert">{inputError}</p>}
    {state === 'loading' ? <p className="insight-empty" role="status">Loading saved events…</p>
      : events.length ? <ul className="r5-list hp-list">{events.map(ev => { const href = safePublisherUrl(ev.url);
        return <li key={ev.id}><strong>{ev.symbol}</strong><span className="hp-meta"><time className="hp-day" dateTime={ev.published_at}>{fmtDay(ev.published_at, timezone)}</time> · {ev.kind.replace(/_/g, ' ')}{ev.source ? ` · ${ev.source}` : ''}</span>
          <span className="hp-title">{href ? <a href={href} target="_blank" rel="noopener noreferrer">{ev.title}</a> : ev.title}</span></li>; })}</ul>
        : state !== 'error' && <p className="insight-empty">{symbol ? `No saved events for ${symbol}.` : 'No saved events yet. They appear after the first news and filing sync.'}</p>}
    {state === 'error' && <p className="hp-error" role="alert">{error} <button type="button" className="button secondary" onClick={() => void fetchPage(symbol, events.length ? cursor : null)}>Try again</button></p>}
    {cursor && state !== 'error' && state !== 'loading' && <div className="r5-actions"><button type="button" className="button secondary" disabled={state === 'more'} onClick={() => void fetchPage(symbol, cursor)}>{state === 'more' ? 'Loading…' : 'Load older'}</button></div>}
    {state === 'ready' && !cursor && events.length > 0 && <p className="insight-empty">That is everything saved{symbol ? ` for ${symbol}` : ''}.</p>}
  </section>;
}
