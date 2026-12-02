import { useState } from 'react';
import { ExternalLink, LoaderCircle, RefreshCw } from 'lucide-react';
import { request } from './api';
import type { EventItem } from './types';
import { IssuerPageCheck } from './IssuerPageCheck';

type VersionBody = {title?:string;summary?:string;url?:string;source?:string;published_at?:string;occurs_at?:string|null};
type Version = {revision:number;observed_at:string|null;change_kind:string;body:VersionBody;diff?:{label:string}[]};
type IssuerObservation = {revision:number;observed_at:string;text:string};
type History = {event_id:string;symbol:string;head:number;total_count:number;offset:number;limit:number;has_more:boolean;tracking_available?:boolean;versions:Version[];issuer_page_observations?:IssuerObservation[];issuer_page_check?:{status:string;last_attempt:string;last_success:string|null;next_attempt_at:string|null;completed_at?:string|null}|null};
const dateLabel=(value?:string|null)=>{if(!value)return 'Date unavailable';const date=new Date(value);return Number.isFinite(date.getTime())?date.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}):'Date unavailable';};
const safeLink=(value?:string)=>{try{const link=new URL(value||'');return link.protocol==='https:'&&!link.username&&!link.password?link.href:undefined;}catch{return undefined;}};
function changeLabel(kind:string){if(kind==='content')return 'Headline or excerpt changed';if(kind==='metadata')return 'Source details changed';if(kind==='baseline')return 'Legacy baseline';return 'First saved version';}

export default function NewsHistory({event}:{event:EventItem}){
 const [history,setHistory]=useState<History|null>(null),[loading,setLoading]=useState(false),[error,setError]=useState('');
 async function load(more=false){if(loading)return;setLoading(true);setError('');try{const params=new URLSearchParams({id:event.id,offset:String(more?history?.versions.length||0:0),limit:'10'});if(more&&history)params.set('head',String(history.head));const result=await request<History>(`/api/research/news/history?${params}`);setHistory(more&&history?{...result,versions:[...history.versions,...result.versions]}:result);}catch(reason){const message=reason instanceof Error?reason.message:'Saved revision history is unavailable.';if(message==='Not found'&&!more){setHistory({event_id:event.id,symbol:event.symbol,head:1,total_count:1,offset:0,limit:10,has_more:false,tracking_available:false,versions:[{revision:1,observed_at:null,change_kind:'baseline',body:{title:event.title,summary:event.summary,url:event.url,source:event.source,published_at:event.published_at,occurs_at:event.occurs_at}}]});}else setError(message);}finally{setLoading(false);}}
 return <details className="news-history" onToggle={toggle=>{if(toggle.currentTarget.open&&!history&&!loading&&!error)void load();}}>
  <summary>Saved story history</summary>
  <div className="news-history-body">
   <p>Shows the versions Folio saved. Observation time is separate from the publisher’s date; a changed excerpt does not establish a new event.</p>
   {history&&history.tracking_available===false&&<p className="news-history-update-note" role="status">The running monitor did not return saved revision history. This is the current item shown as an undated baseline; earlier versions are not confirmed. Update the service before expecting Folio to record future revisions.</p>}
   {history?.issuer_page_check&&<IssuerPageCheck check={history.issuer_page_check}/>}
   {!!history?.issuer_page_observations?.length&&<section className="issuer-page-history">
    <h4>Official issuer page observations</h4>
    <p>These are bounded text snapshots from the same AMD or Intel issuer page. Observation time is when Folio retrieved the text; page edits do not establish a new company event or independent confirmation.</p>
    {history.issuer_page_observations.map((observation,index)=><article className="news-history-version" key={`issuer-${observation.revision}`}>
     <div><strong>Observation {observation.revision}{index===0?' · latest':''}</strong><small>Retrieved by Folio {dateLabel(observation.observed_at)} · Same official source page</small></div>
     <p style={{whiteSpace:'pre-wrap'}}>{observation.text}</p>
     {index===0&&history.issuer_page_observations?.[1]&&<details><summary>Compare with earlier observation</summary><p className="research-muted">Both excerpts are from one issuer page. A difference may reflect page edits or extraction changes.</p><p style={{whiteSpace:'pre-wrap'}}>{history.issuer_page_observations[1].text}</p></details>}
    </article>)}
   </section>}
   {history&&event.kind==='company'&&['AMD','INTC'].includes(event.symbol)&&!event.summary?.trim()&&!history.issuer_page_observations?.length&&<p className="research-muted">No issuer-page text has been saved. Folio checks only supported AMD and Intel release URLs from enabled company feeds, at most once every six hours per story. A page may be unavailable or disallow access.</p>}
   {error&&<div className="news-history-error" role="alert">{error==='Not found'?'The running monitor did not return saved revision history. The current item remains available; earlier versions are not confirmed.':error}<button type="button" className="text-button" disabled={loading} onClick={()=>void load()}><RefreshCw size={12}/> Retry</button></div>}
   {loading&&!history&&<p role="status"><LoaderCircle size={13} className="spin"/> Loading saved revisions…</p>}
   {history?.versions.map(version=>{const href=safeLink(version.body.url),excerpt=version.body.summary?.trim();return <article className="news-history-version" key={version.revision}>
    <div><strong>Revision {version.revision} · {changeLabel(version.change_kind)}</strong><small>{version.observed_at?`Observed by Folio ${dateLabel(version.observed_at)}`:version.change_kind==='baseline'?'Legacy item · observation time unavailable':'Observation time unavailable'} · Publisher date {dateLabel(version.body.published_at)}</small></div>
    <h4>{href?<a href={href} target="_blank" rel="noreferrer">{version.body.title||event.title} <ExternalLink size={12}/></a>:version.body.title||event.title}</h4>
    <p>{excerpt||'No excerpt was saved for this version.'}</p>
    {!!version.diff?.length&&<small>Changed from the next older version: {version.diff.map(item=>item.label).join(' · ')}</small>}
    {href&&<a className="news-history-source" href={href} target="_blank" rel="noreferrer">{version.body.source||event.source||'Original source'} <ExternalLink size={12}/></a>}
   </article>;})}
   {loading&&history&&<p role="status"><LoaderCircle size={13} className="spin"/> Loading older revisions…</p>}
   {history?.has_more&&<button type="button" className="text-button" disabled={loading} onClick={()=>void load(true)}>Load older revisions ({history.versions.length} of {history.total_count})</button>}
   {history&&!history.versions.length&&<p>No saved revisions are available for this item.</p>}
  </div>
 </details>;
}
