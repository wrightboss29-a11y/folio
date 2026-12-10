import { useEffect, useRef, useState } from 'react';
import { ExternalLink, LoaderCircle } from 'lucide-react';
import { request } from './api';
import { displayAIError } from './aiError';
import ArticleImage from './ArticleImage';
import PublisherOpenButton from './PublisherOpenButton';
import { isNewsRoundup, safePublisherUrl } from './publisherArticle';
import './saved-article-reader.css';

type ArticleResult = {text_signals?:{signals:string[];scope_note:string};status:'available'|'blocked'|'unavailable';source?:'publisher_feed'|'publisher_page';message?:string;text?:string;url?:string;fetched_at?:string;truncated?:boolean;can_refresh?:boolean;page_status?:'blocked'|'unavailable';resolved_source?:string;resolved_title?:string;roundup_url?:string};
export type ReaderJob = {id:string;status:string;error:string|null;article_origin?:string;article_source_id?:string;article_captured_at?:string;result:{facts:{quote:string;source_id:string}[];reasoning:{text:string;source_ids:string[]}[];uncertainties:string[];evidence:{id:string;url:string;source:string}[];model:string;scope_note?:string}|null};

function safeLink(value?:string) {
 return safePublisherUrl(value||'');
}

function articleWordCount(text?:string) {
 const trimmed=text?.trim()||'';
 return trimmed?trimmed.split(/\s+/u).length:0;
}

export default function SavedArticleReader({id,origin,source,excerpt,title='Publisher article',url,feedTextAvailable=false,openByDefault=false,readRequested=false,onUnavailable,jobs,aiReady,onRefresh}:{id:string;origin:'company'|'market'|'lead';source:string;excerpt:string;title?:string;url?:string;feedTextAvailable?:boolean;openByDefault?:boolean;readRequested?:boolean;onUnavailable?:()=>void;jobs:ReaderJob[];aiReady:boolean;onRefresh:()=>void}) {
 const [result,setResult]=useState<ArticleResult|null>(null),[loading,setLoading]=useState(false),[error,setError]=useState(''),[queued,setQueued]=useState(false),[queueBusy,setQueueBusy]=useState(false),[savedJob,setSavedJob]=useState<ReaderJob|null>(null);
 const [expanded,setExpanded]=useState(true);
 const [statusCheck,setStatusCheck]=useState(0);
 const requested=useRef(false);
 const roundup=isNewsRoundup(url||'');
 useEffect(()=>{
  if(!(readRequested||openByDefault)||requested.current)return;
  requested.current=true;
  if(!result&&!loading)void load(true);
 },[readRequested,openByDefault]);
 useEffect(()=>{
  if(!result?.fetched_at)return;
  let active=true;
  let timer: number | undefined;
  async function refresh(tries = 0) {
   let pollAgain = queued && tries < 4;
   if (document.visibilityState === 'hidden') {
    timer = window.setTimeout(() => void refresh(tries), 8000);
    return;
   }
   try {
    const response = await request<{job:ReaderJob|null}>('/api/research/article/job',{id,origin,text_source:result?.source});
    if (!active) return;
    setSavedJob(response.job);
    pollAgain = response.job ? ['queued','running'].includes(response.job.status) : pollAgain;
   } catch { /* Retry transient status errors only during an active review. */ }
   if (active && pollAgain) timer = window.setTimeout(() => void refresh(tries + 1), 8000);
  }
  void refresh();
  return ()=>{active=false;window.clearTimeout(timer);};
 },[id,origin,result?.fetched_at,result?.source,queued,statusCheck]);
 async function load(preferPage=false,refreshTruncated=false,refreshSavedPage=false){
  setLoading(true);setError('');
  try {
   const {result: next}=await request<{result:ArticleResult}>('/api/research/article/read',{id,origin,text_source:preferPage?'publisher_page':undefined,refresh_truncated:refreshTruncated,refresh_page:refreshSavedPage});
   if((refreshTruncated||refreshSavedPage)&&next.status!=='available'){
    setError(next.message||'Folio could not refresh the publisher text.');
    return;
   }
   if(refreshSavedPage&&result?.fetched_at&&next.fetched_at===result.fetched_at){
    setError('The background service did not refresh this saved copy. Reopen Folio to load the updated reader; your saved text is still shown.');
    return;
   }
   setQueued(false);setExpanded(true);setResult(next);
   if(next.page_status)onRefresh();
   if(preferPage&&next.status!=='available')onUnavailable?.();
  }
  catch(reason) { setError(reason instanceof Error?reason.message:'The source could not be loaded.'); }
  finally { setLoading(false); }
 }
 async function analyze(){
  setQueueBusy(true);setError('');
  try { await request('/api/research/article/analyze',{id,origin,text_source:result?.source});setQueued(true);onRefresh(); }
  catch(reason) { setError(reason instanceof Error?reason.message:'The review could not be queued.'); }
  finally { setQueueBusy(false); }
 }
 async function retry(jobId:string){
  setQueueBusy(true);setError('');
  try { await request('/api/research/retry',{id:jobId});setQueued(true);onRefresh(); }
  catch(reason) { setError(reason instanceof Error?reason.message:'The review could not be retried.'); }
  finally { setQueueBusy(false); }
 }
 const link=safeLink(result?.url||url),savedLink=safeLink(url||'');
 const job=result?.fetched_at?(((savedJob?.article_origin===origin&&savedJob.article_source_id===id&&savedJob.article_captured_at===result.fetched_at)?savedJob:undefined)||jobs.find(item=>item.article_origin===origin&&item.article_source_id===id&&item.article_captured_at===result.fetched_at)):undefined;
 return <details open={openByDefault||readRequested} className="saved-article-reader"><summary title="Loads the publicly readable article text for this story. Some publishers provide only an excerpt or block access." onClick={event=>{const reader=event.currentTarget.parentElement as HTMLDetailsElement|null;if(reader&&!reader.open&&!result&&!loading)void load(true)}}>Read article</summary>
  {result?.status!=='available'&&<><p>Saved excerpt from {source||'the source'}</p><blockquote>{excerpt||'No excerpt was supplied.'}</blockquote></>}
  <ArticleImage key={origin+':'+id} title={result?.resolved_title||title}
    label={[result?.resolved_source||source, result?.source==='publisher_page'?'Public page text':result?.source==='publisher_feed'?'Saved feed text':'Saved excerpt', result?.truncated?'Capture limit reached':''].filter(Boolean).join(' · ')}
    text={result?.text || excerpt} storageKey={`${origin}:${id}`} contentVersion={result?.fetched_at || ''}/>
  <PublisherOpenButton url={result?.url||url||''} title={result?.resolved_title||title} source={result?.resolved_source||source}/>
  {link&&result?.status!=='available'&&<a className="text-button" href={link} target="_blank" rel="noreferrer">{result?.resolved_source?`Open ${result.resolved_source} article in browser`:'Open article in browser'} <ExternalLink size={12}/></a>}
  {roundup&&savedLink&&result?.resolved_source&&<a className="text-button" href={savedLink} target="_blank" rel="noreferrer">Open original roundup <ExternalLink size={12}/></a>}
  <p>{roundup?(result?.resolved_source?`Matched the saved headline to ${result.resolved_source}. Folio shows the publisher text available under that source’s access rules.`:'This saved link opens a roundup. Folio can match the saved headline to its publisher link, then show text the publisher makes publicly readable.'):'Folio loads publicly readable page text. The capture may omit part of the article; compare it with the original source. If you subscribe, open the publisher link in your browser and sign in there. Subscription and access restrictions stay with the publisher.'}</p>
  <div className="button-row">
   <button type="button" className="text-button" disabled={loading} onClick={()=>void load(true)}>{loading?<><LoaderCircle size={13} className="spin"/>Loading article text…</>:roundup?'Find article and read available text':'Try the public article page'}</button>
   {feedTextAvailable&&<button type="button" className="text-button" disabled={loading} onClick={()=>void load()}>View saved feed text</button>}
  </div>
  {error&&<p role="alert">{error}</p>}
  {result?.source==='publisher_page'&&<button type="button" className="text-button" disabled={loading} onClick={()=>void load(true,!!result.can_refresh,true)}>{result.can_refresh?'Check for more article text':'Refresh text from publisher'}</button>}
  {result&&<div className="saved-article-result" role="status"><small>{result.message}</small>{result.status==='available'&&result.text&&<><p className="saved-article-provenance">{result.source==='publisher_feed'?'Feed-supplied text':'Public page text'} · {result.fetched_at?new Date(result.fetched_at).toLocaleString():'time unavailable'} · {articleWordCount(result.text).toLocaleString()} words{result.truncated?' · Folio capture limit reached':result.source==='publisher_feed'?' · may be an excerpt':' · not truncated by Folio; completeness unverified'}</p>{result.text_signals&&<details className="saved-article-signals"><summary>About this text capture</summary><ul>{result.text_signals.signals.map((signal,index)=><li key={index}>{signal}</li>)}</ul><small>{result.text_signals.scope_note}</small></details>}<button type="button" className="text-button saved-article-expand" aria-pressed={expanded} onClick={()=>setExpanded(value=>!value)}>{expanded?'Use compact reading view':'Show all saved text'}</button><div className={'saved-article-text'+(expanded?' saved-article-text-expanded':'')} tabIndex={expanded?undefined:0} role="region" aria-label="Article text">{result.text.split(/\n\s*\n/).map((paragraph,index)=><p key={index}>{paragraph}</p>)}</div>{link&&<a href={link} target="_blank" rel="noreferrer">Open publisher page in browser <ExternalLink size={12}/></a>}<p>The local model reviews up to 6,000 characters. For longer text, it samples the beginning, middle and end.</p><button type="button" className="text-button" disabled={!aiReady||queueBusy||!!job} onClick={()=>void analyze()}>{job?.status==='ready'?'Local review ready':job?.status==='queued'||job?.status==='running'?'Local review in progress':job?.status==='error'?'Review needs attention':result.source==='publisher_feed'?'Analyze saved feed text with local AI':'Analyze public text with local AI'}</button>{queued&&!job&&<small>Review requested; status may be delayed if the monitor is unavailable.</small>}{((queued&&!job)||job?.status==='queued'||job?.status==='running')&&<button type="button" className="text-button" onClick={()=>setStatusCheck(value=>value+1)}>Check review status</button>}{job?.error&&<><small role="alert">{displayAIError(job.error)}</small><button type="button" className="text-button" disabled={queueBusy} onClick={()=>void retry(job.id)}>Retry review</button></>}{job?.result&&<div className="saved-article-analysis"><strong>Source quotations</strong>{job.result.facts.length===0&&<p>No source quotation passed validation.</p>}{job.result.facts.map((fact,index)=><blockquote key={index}><q>{fact.quote}</q>{job.result!.evidence.filter(item=>item.id===fact.source_id&&safeLink(item.url)).map(item=><a key={item.id} href={safeLink(item.url)} target="_blank" rel="noreferrer">{item.source} ↗</a>)}</blockquote>)}<p>These are source claims, not independent verification. Model-generated implications and uncertainties are withheld for this review.</p><small>{job.result.scope_note||'Partial source review.'} · {job.result.model}</small></div>}</>}</div>}
 </details>;
}
