import { useEffect, useMemo, useState } from 'react';
import { Activity, ExternalLink, LoaderCircle, Sparkles } from 'lucide-react';
import { request } from './api';
import { uniqueIexTradeSeries, type IEXTradeSample } from './iexPriceHistory';
import './iex-move-review.css';

type SavedSource={id:string;title:string;source:string;url:string;published_at:string;excerpt:string;evidence_kind:string;time_relation:string;activity_at?:string;relevance_note?:string};
type Benchmark={symbol:string;label:string;available:boolean;change_pct:number|null;relative_change_pp:number|null;previous_traded_at:string|null;current_traded_at:string|null;coverage_note:string};
type GroupContext={groups:string[];matched_count:number;up_count:number;down_count:number;flat_count:number;median_change_pct:number|null;target_vs_median_pp:number|null;comparators:{symbol:string;change_pct:number;current_traded_at:string}[];available:boolean;coverage_note:string};
type MoveContext={symbol:string;price_window:{previous_price:number;previous_checked_at:string;previous_traded_at:string;current_price:number;current_checked_at:string;current_traded_at:string;change_pct:number;elapsed_hours:number}|null;market_context:Benchmark[];group_context:GroupContext|null;sources:SavedSource[];cause_unconfirmed:boolean;coverage_note:string;error?:string};
type Evidence={id:string;title:string;url:string;source:string;published_at?:string};
type MoveJob={id:string;label:string;status:string;error:string|null;result:{facts:{quote:string;source_id:string}[];reasoning:{text:string;source_ids:string[]}[];uncertainties:string[];evidence:Evidence[];model:string;scope_note?:string}|null};

const safeUrl=(value?:string)=>{try{const parsed=new URL(value||'');return parsed.protocol==='https:'?parsed.href:'';}catch{return '';}};
const when=(value?:string|null)=>{if(!value)return 'time unavailable';const date=new Date(value);return Number.isFinite(date.valueOf())?date.toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}):'time unavailable';};
const pct=(value:number|null|undefined)=>value==null||!Number.isFinite(value)?'—':`${value>0?'+':''}${value.toFixed(2)}%`;

export default function IEXMoveReview({symbol,samples,onOpenAISettings,enabled=true}:{symbol:string;samples:IEXTradeSample[];onOpenAISettings:()=>void;enabled?:boolean}){
 const [context,setContext]=useState<MoveContext|null>(null),[loading,setLoading]=useState(false),[error,setError]=useState('');
 const [jobId,setJobId]=useState(''),[job,setJob]=useState<MoveJob|null>(null),[analyzing,setAnalyzing]=useState(false),[analysisError,setAnalysisError]=useState('');
 const pair=useMemo(()=>{
  const points=uniqueIexTradeSeries(samples,2);
  if(points.length<2)return null;
  const previous=points[points.length-2],current=points[points.length-1];
  if(current.tradeTime<=previous.tradeTime)return null;
  return {previous,current,key:`${previous.checked_at}:${current.checked_at}`,tooWide:current.tradeTime-previous.tradeTime>24*60*60*1000};
 },[samples]);
 useEffect(()=>{
  if(!enabled||!samples.length)return;
  if(!pair||pair.tooWide){setContext(null);setError('');setLoading(false);setJobId('');setJob(null);setAnalysisError('');return;}
  let active=true;
  setLoading(true);setError('');setContext(null);setJobId('');setJob(null);setAnalysisError('');
  void request<{items:MoveContext[]}>('/api/research/move/iex-contexts',{items:[{symbol,from_at:pair.previous.traded_at,to_at:pair.current.traded_at,from_checked_at:pair.previous.checked_at,to_checked_at:pair.current.checked_at}]})
   .then(response=>{if(!active)return;const item=response.items?.[0];if(!item)throw new Error('Saved IEX move context was not returned.');if(item.error)throw new Error(item.error);setContext(item);})
   .catch(reason=>{if(active)setError(reason instanceof Error?reason.message:'Saved IEX move context is unavailable.');})
   .finally(()=>{if(active)setLoading(false);});
  return()=>{active=false;};
 },[symbol,pair?.key,enabled,samples.length]);
 useEffect(()=>{
  if(!jobId)return;
  let active=true;let timer:number|undefined;
  const load=async()=>{try{const found=await request<MoveJob>(`/api/research/job?id=${encodeURIComponent(jobId)}`);if(!active)return;setJob(found);if(['ready','error'].includes(found.status)&&timer)window.clearInterval(timer);}catch(reason){if(active)setAnalysisError(reason instanceof Error?reason.message:'Local analysis progress is unavailable.');}};
  void load();timer=window.setInterval(()=>{if(document.visibilityState==='visible')void load();},4000);
  return()=>{active=false;if(timer)window.clearInterval(timer);};
 },[jobId]);
 async function analyze(){
  if(!pair||pair.tooWide)return;
  setAnalyzing(true);setAnalysisError('');
  try{const queued=await request<{job_id:string}>('/api/research/move/iex-analyze',{symbol,from_at:pair.previous.traded_at,to_at:pair.current.traded_at,from_checked_at:pair.previous.checked_at,to_checked_at:pair.current.checked_at});setJobId(queued.job_id);setJob({id:queued.job_id,label:`${symbol} IEX move review`,status:'queued',error:null,result:null});}
  catch(reason){setAnalysisError(reason instanceof Error?reason.message:'Could not queue the local move review.');}
  finally{setAnalyzing(false);}
 }
 async function retry(){if(!jobId)return;setAnalyzing(true);setAnalysisError('');try{await request('/api/research/retry',{id:jobId});setJob(current=>current?{...current,status:'queued',error:null}:current);}catch(reason){setAnalysisError(reason instanceof Error?reason.message:'Could not retry this review.');}finally{setAnalyzing(false);}}
 if(!enabled||!samples.length)return null;
 if(!pair||pair.tooWide)return <section className="iex-move-review"><div className="iex-move-heading"><div><span className="eyebrow">TRADE INTERVAL REVIEW</span><h4>{pair?.tooWide?'No recent two-check window':'Waiting for two distinct recent trades'}</h4></div><Activity size={16}/></div><p>{pair?.tooWide?'The latest distinct IEX trades are more than 24 hours apart, so Folio will not describe them as one recent move.':'Repeated checks of the same exchange trade are not counted as a price move. Folio needs two distinct IEX trade timestamps within 24 hours.'}</p></section>;
 const priceWindow=context?.price_window;
 const aiSettingsNeeded=/Enable a local AI worker|Choose an installed model/i.test(analysisError);
 return <section className="iex-move-review" aria-labelledby="iex-move-review-title">
  <div className="iex-move-heading"><div><span className="eyebrow">TRADE INTERVAL REVIEW</span><h4 id="iex-move-review-title">What happened between these checks?</h4></div></div>
  {loading&&!context?<p role="status"><LoaderCircle size={14} className="spin"/> Comparing saved trades with saved source records…</p>:error?<p role="alert">{error}</p>:!priceWindow?<p>No exact saved price pair is available for these two monitor checks. Folio will not substitute client-supplied prices.</p>:<>
   <div className="iex-move-price"><strong className={priceWindow.change_pct>=0?'positive':'negative'}>{pct(priceWindow.change_pct)}</strong><span>${priceWindow.previous_price.toFixed(2)} → ${priceWindow.current_price.toFixed(2)}</span><small>{when(priceWindow.previous_traded_at)} to {when(priceWindow.current_traded_at)} · checks {priceWindow.elapsed_hours.toFixed(1)} hours apart</small></div>
   {context?.market_context?.length>0&&<div className="iex-move-benchmarks"><strong>Same-check market comparison</strong>{context.market_context.map(item=><div key={item.symbol}><span><b>{item.symbol}</b> · {item.label}</span><span>{item.available?`${pct(item.change_pct)} · relative ${item.relative_change_pp!>0?'+':''}${item.relative_change_pp!.toFixed(2)} pp`:'Waiting for saved trades'}</span></div>)}<small>Benchmarks use the same monitor checks. IEX is one exchange; timestamps can differ. This comparison does not show what caused the move.</small></div>}
   {context?.group_context&&<div className="iex-move-benchmarks"><strong>Same-group comparison</strong><div><span>{context.group_context.groups.length?context.group_context.groups.join(' · '):'No eligible saved group'}</span><span>{context.group_context.available?`Median ${pct(context.group_context.median_change_pct)} · target vs median ${context.group_context.target_vs_median_pp!>0?'+':''}${context.group_context.target_vs_median_pp!.toFixed(2)} pp`:`${context.group_context.matched_count} eligible peers · need two for a median`}</span></div>{context.group_context.comparators.length>0&&<small>Same-window peers: {context.group_context.comparators.slice(0,8).map(item=>`${item.symbol} ${pct(item.change_pct)}`).join(' · ')}</small>}<small>{context.group_context.coverage_note}</small></div>}
   <div className="iex-move-sources"><strong>Saved news in this interval</strong>{context?.sources.length?context.sources.map(source=><article key={source.id}><div><span>{source.evidence_kind==='company_source'?'Company source':source.evidence_kind==='market_context'?'Market context':'Group topic'}</span><time>{when(source.activity_at||source.published_at)}</time></div><a href={safeUrl(source.url)||undefined} target="_blank" rel="noreferrer">{source.title}{safeUrl(source.url)&&<ExternalLink size={12}/>}</a>{source.excerpt&&<p>{source.excerpt}</p>}{source.relevance_note&&<small>{source.relevance_note}</small>}</article>):<p>No saved company or industry story matched this interval. That does not confirm there was no relevant news.</p>}</div>
   <p className="iex-move-caveat">{context?.coverage_note||'Saved-source timing is possible context, not proof of relevance or cause.'}</p>
   <div className="iex-move-ai"><button type="button" className="text-button" disabled={analyzing||!context?.sources.length||job?.status==='queued'||job?.status==='running'} onClick={()=>void analyze()}><Sparkles size={13}/>{analyzing?'Queueing local review…':job?.status==='ready'?'Local review ready':job?.status==='queued'||job?.status==='running'?'Local review in progress':'Explain with local AI'}</button><small>Uses the saved IEX pair and matched excerpts. No hosted AI call.</small>
    {analysisError&&<div role="alert"><p>{analysisError}</p>{aiSettingsNeeded&&<button type="button" className="text-button" onClick={onOpenAISettings}>Open local AI settings</button>}</div>}
    {(job?.status==='queued'||job?.status==='running')&&<p role="status"><LoaderCircle size={13} className="spin"/> {job.status==='running'?'Local analysis is running.':'Waiting for the local model.'}</p>}
    {job?.status==='error'&&<p role="alert">{job.error||'The local review did not complete.'} <button type="button" className="text-button" disabled={analyzing} onClick={()=>void retry()}>Retry</button></p>}
    {job?.result&&<div className="iex-move-result"><small>{job.result.scope_note||'Partial review of saved excerpts.'} · {job.result.model}</small><h5>Source facts</h5>{job.result.facts.length?job.result.facts.map((fact,index)=><blockquote key={index}><q>{fact.quote}</q><Citation ids={[fact.source_id]} evidence={job.result!.evidence}/></blockquote>):<p>No source quotation passed review.</p>}<h5>Possible explanations · AI inference</h5>{job.result.reasoning.length?job.result.reasoning.map((item,index)=><p key={index}>{item.text}<Citation ids={item.source_ids} evidence={job.result!.evidence}/></p>):<p>The saved evidence does not support a specific explanation.</p>}<h5>What remains uncertain</h5>{job.result.uncertainties.length?<ul>{job.result.uncertainties.map((item,index)=><li key={index}>{item}</li>)}</ul>:<p>No uncertainty was returned; that does not mean none exists.</p>}</div>}
   </div>
  </>}
 </section>;
}

function Citation({ids,evidence}:{ids:string[];evidence:Evidence[]}){return <span className="iex-move-citations">{ids.map(id=>{const item=evidence.find(row=>row.id===id);return item&&safeUrl(item.url)?<a key={id} href={safeUrl(item.url)} target="_blank" rel="noreferrer">{item.source||item.title} ↗</a>:item?<small key={id}>{item.source||item.title}</small>:null;})}</span>;}
