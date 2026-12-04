import { useEffect, useMemo, useState } from 'react';
import { BarChart3, CalendarDays, ExternalLink, RefreshCw, Search, Sparkles } from 'lucide-react';
import type { Bar, EventItem, Instrument } from './types';
import { request } from './api';
import { calendarEventDateKey, dateKeyInTimeZone, formatEventDate, isDateOnlyEvent } from './calendar';
import { displayAIError } from './aiError';
import './earnings-reactions.css';

type Review = { id: string; label: string; status: string; error: string | null; result: { facts: { quote: string; source_id: string }[]; reasoning: { text: string; source_ids: string[] }[]; uncertainties: string[]; evidence: { id: string; title: string; url: string; source: string }[]; scope_note?: string; model: string } | null };
const safeUrl = (value: string) => { try { return new URL(value).protocol === 'https:' ? value : undefined; } catch { return undefined; } };

function eventLocalMinutes(event: EventItem, timezone: string) {
  if (!event.occurs_at || isDateOnlyEvent(event)) return null;
  const parts = new Intl.DateTimeFormat('en-US', { timeZone: timezone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(new Date(event.occurs_at));
  const hour = Number(parts.find(part => part.type === 'hour')?.value), minute = Number(parts.find(part => part.type === 'minute')?.value);
  return Number.isFinite(hour) && Number.isFinite(minute) ? hour * 60 + minute : null;
}

// US markets close at 16:00 New York time whatever zone the user displays; the user's timezone is for display only.
const MARKET_ZONE = 'America/New_York';
function reactionAt(event: EventItem, bars: Bar[], sessions: number) {
  if (!event.occurs_at) return null;
  const day = calendarEventDateKey(event, MARKET_ZONE);
  const localMinutes = eventLocalMinutes(event, MARKET_ZONE);
  // With an exact time, include the event-day close if it was before market close.
  // A date-only event starts with the next available session to avoid guessing its time.
  const includeEventDay = localMinutes !== null && localMinutes < 16 * 60;
  const baseline = bars.filter(bar => includeEventDay ? bar.date < day : bar.date <= day).at(-1);
  const response = bars.filter(bar => includeEventDay ? bar.date >= day : bar.date > day);
  const observed = response[sessions - 1];
  if (!baseline || !observed || !Number.isFinite(baseline.close) || baseline.close <= 0 || !Number.isFinite(observed.close)) return null;
  return { value: (observed.close / baseline.close - 1) * 100, from: baseline.date, through: observed.date, close: observed.close };
}

function ReactionCard({ event, instrument, review, timezone, aiEnabled, busy, pricesConfigured, onConnectPrices, onAnalyze, onRetry }: {
  event: EventItem; instrument: Instrument; review?: Review; timezone: string; aiEnabled: boolean; busy: boolean; pricesConfigured: boolean; onConnectPrices: () => void; onAnalyze: (id: string) => void; onRetry: (id: string) => void;
}) {
  const [open, setOpen] = useState(false), [loading, setLoading] = useState(false), [bars, setBars] = useState<Bar[] | null>(null), [error, setError] = useState('');
  useEffect(() => {
    if (!open || bars || loading) return;
    let active = true;
    setLoading(true); setError('');
    void request<{ bars: Bar[] }>(`/api/history/${encodeURIComponent(event.symbol)}`).then(result => {
      if (active) setBars(result.bars.filter(bar => Number.isFinite(bar.close) && bar.close > 0).sort((a, b) => a.date.localeCompare(b.date)));
    }).catch(reason => { if (active) setError(reason instanceof Error ? reason.message : 'Price history is unavailable.'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [open, bars, loading, event.symbol]);

  const windows = [1, 5, 20].map(sessions => ({ sessions, result: bars ? reactionAt(event, bars, sessions) : null }));
  const result = review?.result, reasoning = result?.reasoning[0];
  const citations = [...new Map((reasoning?.source_ids || []).map(id => result?.evidence.find(item => item.id === id)).filter((item): item is NonNullable<typeof result>['evidence'][number] => !!item && !!safeUrl(item.url)).map(item => [item.id, item])).values()];
  const analysisStatus = review?.status === 'queued' || review?.status === 'running' ? `AI event review ${review.status}.` : review?.status === 'error' ? `AI event review needs attention: ${displayAIError(review.error)}` : '';

  return <article className="earnings-reaction-card">
    <header><div className="earnings-reaction-identity"><span className="research-badge">{event.symbol}</span><strong>{instrument.name}</strong><small>{formatEventDate(event, new Date(event.occurs_at!), timezone)}</small></div><span className="earnings-reaction-reported">Confirmed event</span></header>
    <h4>{event.title || 'Earnings report'}</h4>
    {event.summary && <p className="earnings-reaction-source-summary">{event.summary}</p>}
    <div className="earnings-reaction-actions"><button type="button" className="earnings-reaction-toggle" aria-expanded={open} onClick={() => setOpen(value => !value)}><BarChart3 size={13}/>{open ? 'Hide' : 'Show'} price reaction</button>{safeUrl(event.url) && <a href={safeUrl(event.url)} target="_blank" rel="noreferrer">{event.source || 'Event source'} <ExternalLink size={11}/></a>}</div>
    {open && <section className="earnings-reaction-panel" aria-label={`${event.symbol} price reaction after earnings`}>
      <div className="earnings-reaction-panel-heading"><strong>Observed close-to-close change after the event date</strong><small>Date-only events begin with the next available session. Returns exclude dividends and are context, not proof of cause.</small></div>
      {loading ? <p className="earnings-reaction-muted">Loading saved daily closes…</p> : error ? <p className="earnings-reaction-muted" role="status">{error}</p> : bars?.length ? <>
        <div className="earnings-reaction-windows">{windows.map(({ sessions, result: change }) => <article key={sessions}><span>{sessions === 1 ? 'First close' : `${sessions}th close`}</span><strong className={change ? change.value >= 0 ? 'positive' : 'negative' : ''}>{change ? `${change.value > 0 ? '+' : ''}${change.value.toFixed(2)}%` : '—'}</strong><small>{change ? `${change.from} → ${change.through}` : `Need ${sessions} post-event session${sessions === 1 ? '' : 's'} and a baseline close`}</small></article>)}</div>
        {windows.some(window => window.result) && <small className="earnings-reaction-provider">Based on {bars.length} saved daily closes from {bars[0].source}. Price movement alone does not identify a cause.</small>}
      </> : <div className="earnings-reaction-no-prices"><p>{pricesConfigured ? `No saved daily closes are available for ${event.symbol} yet.` : 'Connect a price source to calculate post-event price changes.'}</p>{!pricesConfigured && <button type="button" className="text-button" onClick={onConnectPrices}>Open price settings</button>}</div>}

      <div className="earnings-reaction-ai"><div className="eyebrow">SOURCE-LINKED EVENT REVIEW</div>{reasoning ? <><p>{reasoning.text}</p>{citations.length > 0 && <div className="earnings-reaction-citations">{citations.map(source => <a key={source.id} href={safeUrl(source.url)} target="_blank" rel="noreferrer">{source.source || 'Original source'} <ExternalLink size={10}/></a>)}</div>}<small>{result?.scope_note || 'Model reasoning is an inference from saved sources; verify the full release and filing.'}</small>{result?.uncertainties?.length ? <details><summary>Uncertainties</summary><ul>{result.uncertainties.slice(0, 4).map((item, index) => <li key={index}>{item}</li>)}</ul></details> : null}</> : review?.status === 'ready' ? <p>No supported event takeaway is saved for this brief.</p> : review?.status === 'error' ? <><p className="earnings-reaction-muted">{analysisStatus}</p><button type="button" className="text-button" disabled={busy || !aiEnabled} onClick={() => onRetry(review.id)}><RefreshCw size={12}/>Retry review</button></> : review ? <p className="earnings-reaction-muted">{analysisStatus || 'AI event review is saved.'}</p> : <><p className="earnings-reaction-muted">No AI event brief is saved for this date.</p><button type="button" className="text-button" disabled={busy || !aiEnabled} title={!aiEnabled ? 'Enable local AI in Reports → AI & connections first' : undefined} onClick={() => onAnalyze(event.id)}><Sparkles size={12}/>Prepare source brief</button></>}</div>
    </section>}
  </article>;
}

export default function EarningsReactions({ events, instruments, jobs, timezone, aiEnabled, busy, pricesConfigured, onConnectPrices, onAnalyze, onRetry }: {
  events: EventItem[]; instruments: Instrument[]; jobs: Review[]; timezone: string; aiEnabled: boolean; busy: boolean; pricesConfigured: boolean; onConnectPrices: () => void; onAnalyze: (id: string) => void; onRetry: (id: string) => void;
}) {
  const [windowDays, setWindowDays] = useState(90), [query, setQuery] = useState(''), [shown, setShown] = useState(12);
  const now = new Date(), today = dateKeyInTimeZone(now, timezone);
  const verified = useMemo(() => new Map(instruments.filter(item => item.verified && item.status === 'watching').map(item => [item.symbol, item])), [instruments]);
  const earnings = useMemo(() => events.filter(event => {
    if (event.kind !== 'earnings' || !event.occurs_at || !verified.has(event.symbol)) return false;
    const eventDay = calendarEventDateKey(event, timezone);
    if (isDateOnlyEvent(event) ? eventDay >= today : Date.parse(event.occurs_at) >= now.valueOf()) return false;
    return windowDays === 0 || eventDay >= dateKeyInTimeZone(new Date(now.valueOf() - windowDays * 86400000), timezone);
  }).sort((a, b) => Date.parse(b.occurs_at!) - Date.parse(a.occurs_at!)), [events, verified, timezone, windowDays, today, now]);
  const term = query.trim().toLocaleLowerCase();
  const filtered = earnings.filter(event => !term || `${event.symbol} ${verified.get(event.symbol)?.name || ''} ${event.title} ${event.summary || ''}`.toLocaleLowerCase().includes(term));

  return <div className="earnings-reactions">
    <section className="panel earnings-reactions-hero"><div className="earnings-reactions-icon"><CalendarDays size={19}/></div><div><div className="eyebrow">CONFIRMED EVENT · OBSERVED PRICE ACTION</div><h2>How stocks moved after earnings</h2><p>Compare the first, fifth, and twentieth available closes after saved earnings dates. A return is a timeline measurement, not an explanation; open the linked brief and original source for context.</p></div></section>
    <section className="panel earnings-reactions-list"><header><div><h3>Past confirmed earnings dates <span>{filtered.length}</span></h3><p>Only dated earnings events for verified tracked companies appear. Price history is loaded only when you open a card.</p></div><label>Window<select aria-label="Earnings reaction history window" value={windowDays} onChange={event => { setWindowDays(Number(event.target.value)); setShown(12); }}><option value={30}>30 days</option><option value={90}>90 days</option><option value={180}>180 days</option><option value={365}>1 year</option><option value={0}>All saved</option></select></label></header>
      <label className="earnings-reactions-search"><Search size={13}/><input type="search" value={query} onChange={event => { setQuery(event.target.value); setShown(12); }} placeholder="Find a ticker, company or event" aria-label="Search earnings reactions"/></label>
      {filtered.length ? <div className="earnings-reaction-cards">{filtered.slice(0, shown).map(event => <ReactionCard key={event.id} event={event} instrument={verified.get(event.symbol)!} review={jobs.find(job => job.id === `earnings-event:${event.id}`)} timezone={timezone} aiEnabled={aiEnabled} busy={busy} pricesConfigured={pricesConfigured} onConnectPrices={onConnectPrices} onAnalyze={onAnalyze} onRetry={onRetry}/>)}</div> : <div className="earnings-reactions-empty"><CalendarDays size={22}/><strong>{query.trim() ? 'No earnings events match this search' : 'No past confirmed earnings dates in this window'}</strong><p>{query.trim() ? 'Try another ticker or a longer date window.' : 'Folio only includes source-backed dates saved in your event calendar. Unconfirmed estimates are not added.'}</p></div>}
      {filtered.length > shown && <button type="button" className="text-button earnings-reactions-more" onClick={() => setShown(value => value + 12)}>Show more · {filtered.length - shown} remaining</button>}
    </section>
  </div>;
}
