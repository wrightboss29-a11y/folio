import { FormEvent, useState } from 'react';
import { ExternalLink, Search } from 'lucide-react';
import { request } from './api';
import SavedArticleReader, { type ReaderJob } from './SavedArticleReader';
import { safePublisherUrl } from './publisherArticle';

type SavedResult = {id:string; title:string; site:string; snippet:string; original_urls:string[]; last_seen_at:string};
type Response = {query:string; count:number; limit:number; has_more:boolean; items:SavedResult[]};

export default function SavedLeadSearch({jobs,aiReady,onRefresh,readerAvailable}:{jobs:ReaderJob[];aiReady:boolean;onRefresh:()=>void;readerAvailable:boolean}) {
 const [query,setQuery]=useState(''), [busy,setBusy]=useState(false), [error,setError]=useState('');
 const [result,setResult]=useState<Response|null>(null);
 async function search(event:FormEvent) {
  event.preventDefault();
  if (!query.trim() || busy) return;
  setBusy(true); setError(''); setResult(null);
  try {
   const params=new URLSearchParams({q:query.trim()});
   setResult(await request<Response>(`/api/research/discovery/archive-search?${params}`));
  } catch (reason) {
   setError(reason instanceof Error ? `${reason.message} The monitor may need an update before archive search is available.` : 'Saved-lead search is unavailable.');
  } finally { setBusy(false); }
 }
 async function loadMore() {
  const last=result?.items.at(-1);
  if (!result || !last || busy) return;
  setBusy(true); setError('');
  try {
   const params=new URLSearchParams({q:result.query,before_seen:last.last_seen_at,before_id:last.id});
   const page=await request<Response>(`/api/research/discovery/archive-search?${params}`);
   setResult(current=>{
    if (!current || current.query!==page.query) return current;
    const seen=new Set(current.items.map(item=>item.id));
    return {...page,items:[...current.items,...page.items.filter(item=>!seen.has(item.id))]};
   });
  } catch (reason) { setError(reason instanceof Error ? reason.message : 'Could not load more saved leads.'); }
  finally { setBusy(false); }
 }
 return <section className="web-discovery-results" aria-label="Search all saved leads">
  <form onSubmit={search}><label htmlFor="saved-archive-search">Search all saved discovery leads</label><div className="web-discovery-input"><input id="saved-archive-search" type="search" maxLength={120} value={query} onChange={event=>setQuery(event.target.value)} placeholder="Ticker, company, topic or publisher"/><button disabled={busy||!query.trim()}><Search size={14}/>{busy?'Searching…':'Search saved leads'}</button></div></form>
  <small>Searches saved titles, previews and discovery context on this device. Results are unverified search leads.</small>
  {error&&<p role="alert">{error}</p>}
  {result&&<div aria-live="polite"><p>{result.count} saved leads match “{result.query}” · {result.items.length} loaded. Results can change as background discovery updates the archive.</p>{result.items.map(item=>{const url=safePublisherUrl(item.original_urls?.[0]||'');return <article key={item.id}><div><span>{item.site||'Source not supplied'}</span><small>Last found {new Date(item.last_seen_at).toLocaleString()}</small></div>{url?<a href={url} target="_blank" rel="noreferrer">{item.title||'Untitled lead'} <ExternalLink size={12}/></a>:<strong>{item.title||'Untitled lead'}</strong>}{item.snippet&&<p>{item.snippet}</p>}{readerAvailable&&url&&<SavedArticleReader id={item.id} origin="lead" source={item.site} excerpt={item.snippet||''} title={item.title} url={url} jobs={jobs} aiReady={aiReady} onRefresh={onRefresh}/>}</article>;})}{result.has_more&&<button type="button" disabled={busy} onClick={()=>void loadMore()}>{busy?'Loading…':'Load more matches'}</button>}</div>}
 </section>;
}
