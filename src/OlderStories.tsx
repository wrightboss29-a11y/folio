import { useRef, useState } from 'react';
import { request } from './api';
import { Timestamp } from './Timestamp';
import { mergeOlder, olderCursor, olderUrl } from './olderNews';
import type { EventItem } from './types';
import './older-stories.css';

type Page = { items: EventItem[]; total: number; has_more: boolean; snapshot: number; available_sources?: string[] };
const httpsLink = (value?: string) => { try { const link = new URL(value || ''); return link.protocol === 'https:' && !link.username && !link.password ? link.href : undefined; } catch { return undefined; } };
const day = (value?: string) => { const time = Date.parse(value || ''); return Number.isFinite(time) ? new Date(time).toLocaleDateString(undefined, { dateStyle: 'medium' }) : '—'; };

/** Stories older than the loaded feed, from the saved archive. Pages by time from a fixed snapshot; one row per link. */
export default function OlderStories({ news, tracked }: { news: EventItem[]; tracked: string[] }) {
  const [scope, setScope] = useState<'market' | 'mine'>('market'), [ticker, setTicker] = useState(''), [source, setSource] = useState(''), [q, setQ] = useState('');
  const [items, setItems] = useState<EventItem[]>([]), [total, setTotal] = useState<number | null>(null), [hasMore, setHasMore] = useState(false);
  const [sources, setSources] = useState<string[]>([]), [loading, setLoading] = useState(false), [error, setError] = useState('');
  const snapshot = useRef<number | undefined>(undefined), token = useRef(0);
  const loaded = news.filter(item => !item.occurs_at).map(item => item.published_at);
  const symbols = ticker ? [ticker] : scope === 'mine' ? tracked : [];

  async function load(more: boolean) {
    const cursor = more ? olderCursor(items.map(item => item.published_at)) : olderCursor(loaded);
    if (!cursor) { setError('No dated stories are loaded yet, so there is no starting point.'); return; }
    const mine = ++token.current;
    setLoading(true); setError('');
    try {
      const page = await request<Page>(olderUrl({ cursor, snapshot: more ? snapshot.current : undefined, q, source, symbols, restrict: scope === 'mine' }));
      if (mine !== token.current) return;
      snapshot.current = page.snapshot;
      setItems(current => more ? mergeOlder(current, page.items) : page.items);
      setTotal(page.total); setHasMore(page.has_more);
      if (page.available_sources) setSources(page.available_sources);
    } catch (reason) { if (mine === token.current) setError(reason instanceof Error ? reason.message : 'Older stories could not load.'); }
    finally { if (mine === token.current) setLoading(false); }
  }
  const reset = () => { token.current++; snapshot.current = undefined; setItems([]); setTotal(null); setHasMore(false); setError(''); setLoading(false); };
  const newest = items[0]?.published_at, oldest = items.at(-1)?.published_at;

  return <details className="panel older-stories"><summary><strong>Older saved stories</strong><span>Beyond the {loaded.length} loaded · saved archive</span></summary>
    <form className="older-stories-controls" onSubmit={event => { event.preventDefault(); reset(); void load(false); }}>
      <label>Scope<select value={scope} onChange={event => { setScope(event.target.value as 'market' | 'mine'); reset(); }}><option value="market">Whole market</option><option value="mine">My stocks</option></select></label>
      <label>Ticker<select value={ticker} onChange={event => { setTicker(event.target.value); reset(); }}><option value="">All {scope === 'mine' ? 'my stocks' : 'tickers'}</option>{tracked.map(symbol => <option key={symbol}>{symbol}</option>)}</select></label>
      <label>Publisher<select value={source} onChange={event => { setSource(event.target.value); reset(); }}><option value="">All publishers</option>{sources.map(name => <option key={name}>{name}</option>)}{source && !sources.includes(source) && <option>{source}</option>}</select></label>
      <label className="older-stories-search">Search<input type="search" value={q} maxLength={160} onChange={event => setQ(event.target.value)} placeholder="Headline, excerpt or publisher"/></label>
      <button type="submit" className="button secondary" disabled={loading}>{loading && !items.length ? 'Loading…' : 'Show older stories'}</button>
    </form>
    <p className="older-stories-note">Starts one second before the oldest loaded story and pages back from a fixed snapshot, so new arrivals do not shift the list. Repeated links are shown once with a count. Tickers are Folio's own text matches, not publisher relevance scores.</p>
    {error && <p className="older-stories-error" role="alert">{error}</p>}
    {total !== null && <p className="older-stories-span" role="status">{items.length ? `Showing ${items.length} of ${total} older stories · ${day(oldest)} to ${day(newest)}` : 'No older saved stories match these filters.'}</p>}
    {!!items.length && <ul className="older-stories-list">{items.map(item => { const link = httpsLink(item.url); return <li key={item.id}>
      <div>{link ? <a href={link} target="_blank" rel="noreferrer">{item.title}</a> : <span>{item.title}</span>}</div>
      <small>{item.source || 'Source unavailable'} · <Timestamp value={item.published_at}>{day(item.published_at)}</Timestamp>{item.symbol && <b className="older-stories-tag">{item.symbol}</b>}{(item.mentioned_tickers || []).filter(mention => mention.symbol !== item.symbol).slice(0, 3).map(mention => <b className="older-stories-tag" key={mention.symbol} title={mention.basis}>{mention.symbol}</b>)}{(item.same_source_count || 1) > 1 && <em> · same link saved {item.same_source_count} times</em>}</small>
    </li>; })}</ul>}
    {hasMore && <button type="button" className="button secondary" disabled={loading} onClick={() => void load(true)}>{loading ? 'Loading…' : 'Load older'}</button>}
  </details>;
}
