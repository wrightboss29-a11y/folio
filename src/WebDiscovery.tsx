import { FormEvent, useEffect, useMemo, useRef, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { startVisibleInterval } from './visibleInterval';
import { BookmarkPlus, Check, ExternalLink, RefreshCw, Search } from 'lucide-react';
import { request } from './api';
import SavedArticleReader, { type ReaderJob } from './SavedArticleReader';
import SavedLeadSearch from './SavedLeadSearch';
import { classifyDiscoveryLead, DISCOVERY_LEAD_CATEGORIES, discoveryLeadCategoryLabel, DiscoveryLeadCategory } from './discoveryLeadQuality';
import { discoveryEngines, matchesDiscoveryEngine } from './discoveryEngineFilter';
import './web-discovery.css';
import './web-discovery-auto-read.css';

type Result={url:string;title:string;snippet:string;site:string;engines:string[]|string};
type SearchResponse={available:boolean;query:string;items:Result[];message:string};
type LeadReviewStatus='unreviewed'|'useful'|'wrong_match'|'duplicate'|'stale';
type LeadReadStatus='queued'|'reading'|'available'|'blocked'|'unavailable'|'error'|'cancelled';
type Lead={id:string;original_urls:string[];title:string;snippet:string;site:string;engines:string[];queries:string[];symbols:string[];themes:string[];published_at:string|null;published_label:string;source_type:string;first_seen_at:string;last_seen_at:string;review_status?:LeadReviewStatus;reviewed_at?:string|null;article_read_status?:LeadReadStatus|null;article_read_message?:string|null;article_read_at?:string|null};
type DiscoverySource={status:string;message:string;last_attempt:string|null;last_success:string|null};
type DiscoveryRunState={next_run_at:string|null;last_query:string;last_result_count:number};
type ReviewSummary={reviewed:number;useful:number;wrong_match:number;duplicate:number;stale:number;useful_share_pct:number|null;engines:{engine:string;reviewed:number;useful:number;useful_share_pct:number}[]};
type DiscoveryState={source:DiscoverySource|null;gdelt_source:DiscoverySource|null;google_source?:DiscoverySource|null;items:Lead[];count:number;limit:number;has_more?:boolean;cap_reached?:boolean;interval_minutes:number;gdelt_interval_minutes:number;google_interval_minutes?:number;query_count:number;state:DiscoveryRunState;gdelt_state:DiscoveryRunState;google_state?:DiscoveryRunState|null;review_summary?:ReviewSummary;auto_read_enabled?:boolean};
type RelatedSource={id:string;title:string;url:string;source:string;published_at:string|null;symbol:string;origin:string};
type RelatedResponse={items:RelatedSource[];message:string};
type LeadFilter='all'|DiscoveryLeadCategory;
type LeadReviewFilter='all'|LeadReviewStatus;
const REVIEW_CHOICES:{status:Exclude<LeadReviewStatus,'unreviewed'>;label:string}[]=[{status:'useful',label:'Useful'},{status:'wrong_match',label:'Wrong match'},{status:'duplicate',label:'Duplicate'},{status:'stale',label:'Stale / broken'}];
const REVIEW_LABELS:Record<LeadReviewStatus,string>={unreviewed:'Not rated',useful:'Useful lead',wrong_match:'Wrong match',duplicate:'Duplicate',stale:'Stale / broken'};
const LEAD_READ_LABELS:Record<LeadReadStatus,string>={queued:'Page queued',reading:'Reading page',available:'Page text saved',blocked:'Page not read',unavailable:'Page unavailable',error:'Read needs attention',cancelled:'Auto-read stopped'};
const LEADS_PER_PAGE=30;

function hostLabel(value:string){try{return new URL(value).hostname;}catch{return 'Original result';}}
function leadTimeOrder(a:Lead,b:Lead){return Date.parse(b.last_seen_at)-Date.parse(a.last_seen_at)||b.id.localeCompare(a.id);}
function mergeLeadPages(current:DiscoveryState,fresh:DiscoveryState):DiscoveryState{
 const byId=new Map(current.items.map(item=>[item.id,item]));
 const foundNewLead=fresh.items.some(item=>!byId.has(item.id));
 fresh.items.forEach(item=>byId.set(item.id,item));
 const items=[...byId.values()].sort(leadTimeOrder);
 // A refresh reads only the newest page. If older pages were already loaded,
 // its has_more flag describes that first page, not the whole loaded archive.
 // A constant total does not prove the archive is unchanged: expired leads can
 // be replaced by new ones between refreshes. In that case ask the server
 // whether there are older pages instead of relying on our cached item count.
 const hasMore = current.has_more === false && !foundNewLead && fresh.count <= items.length
  ? false : (fresh.has_more ?? fresh.count > items.length);
 return {...fresh,items,has_more:hasMore};
}

function WebDiscovery({symbol,jobs,aiReady,onRefresh}:{symbol:string;jobs:ReaderJob[];aiReady:boolean;onRefresh:()=>void}){
 const [query,setQuery]=useState(''),[busy,setBusy]=useState(false),[result,setResult]=useState<SearchResponse|null>(null),[error,setError]=useState('');
 const [leadSaveState,setLeadSaveState]=useState<Record<string,{status:'saving'|'saved'|'error';message?:string}>>({});
 const [background,setBackground]=useState<DiscoveryState|null>(null),[backgroundError,setBackgroundError]=useState(''),[backgroundBusy,setBackgroundBusy]=useState(false),[olderBusy,setOlderBusy]=useState(false);
 const [leadArticleSupport,setLeadArticleSupport]=useState<boolean|null>(null);
 const lastLeadProbe=useRef<string|undefined>(undefined);
 const [usefulLeads,setUsefulLeads]=useState<{id:string;title:string;site:string;snippet:string;url:string;reviewed_at:string}[]|null>(null);
 const [usefulReader,setUsefulReader]=useState(''),[usefulQuery,setUsefulQuery]=useState('');
 const [usefulBusy,setUsefulBusy]=useState(false),[usefulError,setUsefulError]=useState('');
 const loadUseful=async()=>{setUsefulBusy(true);setUsefulError('');try{const result=await request<{items:NonNullable<typeof usefulLeads>}>('/api/research/discovery/useful');setUsefulLeads(result.items);}catch(reason){setUsefulError(reason instanceof Error?reason.message:'Could not load useful leads.');}finally{setUsefulBusy(false);}};
  const [leadFilter,setLeadFilter]=useState<LeadFilter>('all'),[leadLimit,setLeadLimit]=useState(LEADS_PER_PAGE),[captureLeadId,setCaptureLeadId]=useState('');
 const [savedLeadQuery,setSavedLeadQuery]=useState(''),[leadOrder,setLeadOrder]=useState<'quality'|'recent'|'first'>('quality');
 const [reviewFilter,setReviewFilter]=useState<LeadReviewFilter>('all'),[engineFilter,setEngineFilter]=useState(''),[reviewBusy,setReviewBusy]=useState(''),[reviewErrors,setReviewErrors]=useState<Record<string,string>>({});
 const [related,setRelated]=useState<Record<string,RelatedResponse>>({}),[relatedBusy,setRelatedBusy]=useState('');
 const refreshBackground=async()=>{try{const params=new URLSearchParams({limit:'500'});const fresh=await request<DiscoveryState>(`/api/research/discovery?${params}`);setBackground(current=>current?mergeLeadPages(current,fresh):fresh);setBackgroundError('');}catch(reason){setBackgroundError(reason instanceof Error?reason.message:'Background search status is unavailable.');}};
 useEffect(()=>{void refreshBackground();return startVisibleInterval(()=>void refreshBackground(),60000);},[]);
 const leadProbeId=background?.items[0]?.id || usefulLeads?.[0]?.id;
 const checkLeadArticleSupport=async(id:string|undefined=leadProbeId||lastLeadProbe.current)=>{if(!id){setLeadArticleSupport(null);return;}lastLeadProbe.current=id;setLeadArticleSupport(null);try{await request<{result:{job:unknown|null}}>('/api/research/article/job',{id,origin:'lead'});setLeadArticleSupport(true);}catch{setLeadArticleSupport(false);}};
 useEffect(()=>{if(leadProbeId)void checkLeadArticleSupport(leadProbeId);},[leadProbeId]);
 const refreshNow=async()=>{setBackgroundBusy(true);try{await request('/api/refresh',{});await refreshBackground();}catch(reason){setBackgroundError(reason instanceof Error?reason.message:'Could not refresh local source checks.');}finally{setBackgroundBusy(false);}};
 const run=async(event:FormEvent)=>{
  event.preventDefault();
  if(!query.trim()||busy)return;
  setBusy(true);setError('');
  try{const params=new URLSearchParams({q:query.trim()});setResult(await request<SearchResponse>(`/api/research/web-search?${params}`));}
  catch(reason){setError(reason instanceof Error?reason.message:'Local web search is unavailable.');setResult(null);}
  finally{setBusy(false);}
 };
 const useTicker=()=>{if(symbol!=='all')setQuery(current=>current.trim()&& !new RegExp(`(^|\\W)${symbol}(\\W|$)`,'i').test(current)?`${symbol} ${current}`:current||`${symbol} news`);};
 const saveLead=async(item:Result)=>{
  const key=`${item.url}\n${item.title}`;
  if(leadSaveState[key]?.status==='saving'||leadSaveState[key]?.status==='saved')return;
  setLeadSaveState(current=>({...current,[key]:{status:'saving'}}));
  try{
   if(!item.url.trim())throw Error('This result has no source link, so it was not saved.');
   const engines=Array.isArray(item.engines)?item.engines.join(', '):item.engines||'Not provided';
   const text=[
    'STATUS: Unverified web-search lead. This is a search preview, not a verified Folio news item or full article.',
    `Search query: ${result?.query||query.trim()}`,
    `Publisher/site label: ${item.site||'Not provided'}`,
    `Discovery engines: ${engines}`,
    item.snippet.trim()?`Search preview (not full text):\n${item.snippet.trim().slice(0,8000)}`:'Search preview: No excerpt supplied.',
    'Follow-up: Open the original source and verify its date, publisher context, and full page before treating it as evidence.'
   ].join('\n\n');
   await request('/api/research/document',{title:`Unverified search lead: ${(item.title||item.site||'Untitled result').trim().slice(0,270)}`,text,symbol:symbol==='all'?'':symbol,url:item.url});
   setLeadSaveState(current=>({...current,[key]:{status:'saved',message:'Saved in Documents. It remains an unverified lead; no news item, AI review, or alert was created.'}}));
  }catch(reason){
   setLeadSaveState(current=>({...current,[key]:{status:'error',message:reason instanceof Error?reason.message:'Could not save this lead in Documents.'}}));
  }
 };
 const saveBackgroundLead=async(lead:Lead)=>{
  const key=`background:${lead.id}`;
  if(leadSaveState[key]?.status==='saving'||leadSaveState[key]?.status==='saved')return;
  setLeadSaveState(current=>({...current,[key]:{status:'saving'}}));
  try{
   const urls=lead.original_urls.slice(0,5);
   const text=[
    'STATUS: Unverified saved search lead. This is search-index metadata and a short preview, not a publisher-verified news item or full article.',
    `Publisher/site label: ${lead.site||'Not provided'}`,
    `Discovery source type: ${lead.source_type.replaceAll('_',' ')}`,
    `Search engines: ${lead.engines.filter(Boolean).join(', ')||'Not provided'}`,
    `Search terms: ${lead.queries.join(' · ')||'Not provided'}`,
    `Ticker queries: ${lead.symbols.join(', ')||'None'}`,
    `Theme queries: ${lead.themes.join(', ')||'None'}`,
    `Publisher time supplied by index: ${lead.published_at||lead.published_label||'Not supplied'}`,
    `First observed by Folio: ${lead.first_seen_at}`,
    `Last observed by Folio: ${lead.last_seen_at}`,
    `Search preview (not full text):\n${lead.snippet.slice(0,8000)||'No preview supplied.'}`,
    `Original result URLs:\n${urls.join('\n')||'No URL supplied.'}`,
    'Follow-up: Open the original publisher page and verify its date, full context, and claims before using it as evidence.'
   ].join('\n\n');
   await request('/api/research/document',{title:`Unverified saved search lead: ${(lead.title||lead.site||'Untitled result').trim().slice(0,270)}`,text,symbol:lead.symbols.length===1?lead.symbols[0]:'',url:urls[0]||''});
   setLeadSaveState(current=>({...current,[key]:{status:'saved',message:'Saved in Documents. It remains an unverified lead; no news item, AI review, or alert was created.'}}));
  }catch(reason){
   setLeadSaveState(current=>({...current,[key]:{status:'error',message:reason instanceof Error?reason.message:'Could not save this lead in Documents.'}}));
  }
 };
 const compareLead=async(leadId:string)=>{
  setRelatedBusy(leadId);
  try{const params=new URLSearchParams({id:leadId});const value=await request<RelatedResponse>(`/api/research/discovery/related?${params}`);setRelated(current=>({...current,[leadId]:value}));}
  catch(reason){setRelated(current=>({...current,[leadId]:{items:[],message:reason instanceof Error?reason.message:'Local saved-coverage search is unavailable.'}}));}
  finally{setRelatedBusy('');}
 };
 const reviewLead=async(leadId:string,status:LeadReviewStatus)=>{
  if(reviewBusy)return;
  setReviewBusy(leadId);setReviewErrors(current=>({...current,[leadId]:''}));
  try{
   const response=await request<{result:{lead_id:string;status:LeadReviewStatus;reviewed_at:string|null;article_read_status:LeadReadStatus|null;article_read_message:string|null;auto_read_enabled:boolean;summary:ReviewSummary}}>('/api/research/discovery/review',{lead_id:leadId,status});
   setBackground(current=>current?{...current,auto_read_enabled:response.result.auto_read_enabled,review_summary:response.result.summary,items:current.items.map(item=>item.id===leadId?{...item,review_status:response.result.status,reviewed_at:response.result.reviewed_at,article_read_status:response.result.article_read_status,article_read_message:response.result.article_read_message}:item)}:current);
   if(status!=='useful'){setUsefulLeads(current=>current?.filter(item=>item.id!==leadId)||null);setUsefulReader(current=>current===leadId?'':current);}
  }catch(reason){setReviewErrors(current=>({...current,[leadId]:reason instanceof Error?reason.message:'Could not save your lead review.'}));}
  finally{setReviewBusy('');}
 };
 const loadOlderLeads=async()=>{
  const current=background,oldest=current?.items.at(-1);
  if(!current||!oldest||olderBusy||!current.has_more)return;
  setOlderBusy(true);
  try{
   const params=new URLSearchParams({limit:'500',before_seen:oldest.last_seen_at,before_id:oldest.id});
   const page=await request<DiscoveryState>(`/api/research/discovery?${params}`);
   setBackground(latest=>{
    if(!latest)return page;
    const byId=new Map(latest.items.map(item=>[item.id,item]));
    page.items.forEach(item=>{if(!byId.has(item.id))byId.set(item.id,item);});
    const items=[...byId.values()].sort(leadTimeOrder);
    return {...latest,count:page.count,limit:page.limit,cap_reached:page.cap_reached??latest.cap_reached,items,
     has_more:page.items.length>0&&(page.has_more??page.count>items.length)};
   });
   setBackgroundError('');
  }catch(reason){setBackgroundError(reason instanceof Error?reason.message:'Could not load older saved leads.');}
  finally{setOlderBusy(false);}
 };
 const rankedLeads=useMemo(()=>{const term=savedLeadQuery.trim().toLocaleLowerCase();return [...(background?.items||[])]
  .filter(lead=>!term||[lead.title,lead.snippet,lead.site,...lead.symbols,...lead.themes,...lead.queries,...lead.engines].join(' ').toLocaleLowerCase().includes(term))
  .map(lead=>({lead,quality:classifyDiscoveryLead(lead)}))
  .sort((a,b)=>leadOrder==='first'?Date.parse(b.lead.first_seen_at)-Date.parse(a.lead.first_seen_at):leadOrder==='recent'?Date.parse(b.lead.last_seen_at)-Date.parse(a.lead.last_seen_at):a.quality.rank-b.quality.rank||Date.parse(b.lead.last_seen_at)-Date.parse(a.lead.last_seen_at));},[background?.items,savedLeadQuery,leadOrder]);
 const engines=useMemo(()=>discoveryEngines(background?.items||[]),[background?.items]);
 const engineLeads=rankedLeads.filter(item=>matchesDiscoveryEngine(item.lead,engineFilter));
 const leadCounts=useMemo(()=>engineLeads.reduce<Record<DiscoveryLeadCategory,number>>((counts,item)=>{counts[item.quality.category]++;return counts;},{official:0,article:0,analysis:0,reference:0,index:0,unclear:0}),[engineLeads]);
 const reviewFiltered=reviewFilter==='all'?engineLeads:engineLeads.filter(item=>(item.lead.review_status||'unreviewed')===reviewFilter);
 const filteredLeads=leadFilter==='all'?reviewFiltered:reviewFiltered.filter(item=>item.quality.category===leadFilter);
 const visibleLeads=filteredLeads.slice(0,leadLimit);
 const captureLead=visibleLeads.find(item=>item.lead.id===captureLeadId)?.lead||visibleLeads[0]?.lead;
 const gdeltStatus=background?('gdelt_source'in background?background.gdelt_source?.status||'checking':'pending service restart'):'checking';
 const googleStatus=background?('google_source'in background?background.google_source?.status||'starting':'pending service restart'):'checking';
 return <section className="panel web-discovery" aria-label="Search the web with SearXNG, GDELT, and Google News RSS">
  <header><div><div className="eyebrow">WEB DISCOVERY</div><h3>Search beyond saved feeds</h3><p>Manual searches prefer local SearXNG. Google News RSS is used only if SearXNG cannot return results; HTTP 403 and 429 responses are not bypassed. Background discovery rotates one tracked name or theme every 15 minutes through SearXNG, GDELT and Google News RSS. Public search services receive query terms only—not positions, costs, credentials, private notes, or brokerage data. Google limits its RSS feed to personal, non-commercial feed readers.</p></div><span className="research-badge">SearXNG · GDELT · Google News RSS</span></header>
  <form onSubmit={run}><label htmlFor="folio-web-search">Ticker, company, or topic</label><div className="web-discovery-input"><input id="folio-web-search" type="search" value={query} maxLength={180} onChange={event=>setQuery(event.target.value)} placeholder={symbol==='all'?'e.g. NVDA Blackwell supply or nuclear policy':`e.g. ${symbol} latest company news`} /><button type="submit" disabled={busy||!query.trim()}><Search size={14}/>{busy?'Searching…':'Search'}</button>{symbol!=='all'&&<button type="button" className="web-ticker-button" onClick={useTicker}>Use {symbol}</button>}</div></form>
  <p className="web-discovery-note">When SearXNG cannot return results for a reason other than HTTP 403 or 429, Google News RSS receives the manual search text. Do not include private information in searches. Google says the feed is for personal, non-commercial feed readers. Results are headline leads only; you can save a preview to Documents, separate from news, AI reviews, and alerts. Open the publisher to confirm the date and full context.</p>
  {error&&<p className="web-discovery-message" role="alert">{error}</p>}
  {result&&<div className="web-discovery-results" aria-live="polite"><p className="web-discovery-message">{result.message}</p>{result.items.map((item,index)=>{const key=`${item.url}\n${item.title}`,save=leadSaveState[key];return <article key={`${item.url}:${index}`}><div><span>{item.site}</span>{item.engines&&<small>via {Array.isArray(item.engines)?item.engines.join(', '):item.engines}</small>}</div><a href={item.url} target="_blank" rel="noreferrer">{item.title}<ExternalLink size={12}/></a>{item.snippet&&<p>{item.snippet}</p>}<div className="web-lead-actions"><button type="button" className="web-lead-save" disabled={save?.status==='saving'||save?.status==='saved'} onClick={()=>void saveLead(item)}>{save?.status==='saving'?<><RefreshCw size={12} className="spin"/>Saving…</>:save?.status==='saved'?<><Check size={12}/>Saved in Documents</>:<><BookmarkPlus size={12}/>Save lead for research</>}</button>{save?.message&&<small role={save.status==='error'?'alert':'status'}>{save.message}</small>}</div></article>})}</div>}
  <details className="web-background" open={false}><summary>Background discovery · {background?`${background.count} saved leads · SearXNG ${background.source?.status||'starting'} · GDELT ${gdeltStatus} · Google News RSS ${googleStatus}`:'checking status'}</summary>
   <div className="web-background-content"><div className="web-background-heading"><p>{background?.source?.message||backgroundError||'Local SearXNG, GDELT, and Google News RSS each search one ticker or theme every 15 minutes.'} {background?.query_count?`Each provider rotates through ${background.query_count} queries, about ${(background.query_count*(background.google_interval_minutes||15)/60).toFixed(1)} hours per round.`:''} Background discovery saves links and short previews only. {leadArticleSupport?'Mark a lead Useful to queue a paced public-page read.' :'Article-reader availability has not been confirmed. You can open the original publisher link.'} {background?.auto_read_enabled?'Queued page reads run one at a time, at most 6 per day, honor robots.txt and publisher delays, and never create News items or alerts. Requests go directly from the Folio monitor computer to the publisher.' :'Automatic page reading is off; use Read source text manually when available.'}</p><button type="button" onClick={()=>void refreshNow()} disabled={backgroundBusy}><RefreshCw size={12}/>{backgroundBusy?'Refreshing…':'Refresh sources'}</button></div>
    <div className="web-discovery-providers" aria-label="Discovery provider status">
     <p><strong>Local SearXNG</strong> · {background?.source?.status||'checking'} · Last success: {background?.source?.last_success?new Date(background.source.last_success).toLocaleString():'not recorded'} · Next: {background?.state?.next_run_at?new Date(background.state.next_run_at).toLocaleString():'not scheduled'}</p>
     <p><strong>GDELT public index</strong> · {gdeltStatus} · Last success: {background?.gdelt_source?.last_success?new Date(background.gdelt_source.last_success).toLocaleString():'not recorded'} · Next: {background?.gdelt_state?.next_run_at?new Date(background.gdelt_state.next_run_at).toLocaleString():'not scheduled'}</p>
     <p><strong>Google News RSS</strong> · {googleStatus} · Last success: {background?.google_source?.last_success?new Date(background.google_source.last_success).toLocaleString():'not recorded'} · Next: {background?.google_state?.next_run_at?new Date(background.google_state.next_run_at).toLocaleString():'not scheduled'}</p>
    </div>
    {background?.review_summary&&<section className="web-review-summary" aria-label="Your saved search lead ratings"><div><strong>{background.review_summary.reviewed} leads rated</strong><span>{background.review_summary.useful_share_pct==null?'Rate leads to measure search quality':`${background.review_summary.useful_share_pct}% marked useful`}</span><small>{background.review_summary.useful} useful · {background.review_summary.wrong_match} wrong match · {background.review_summary.duplicate} duplicate · {background.review_summary.stale} stale or broken</small></div>{background.review_summary.engines.length>0&&<div className="web-review-engine-list"><strong>Useful share by search engine</strong>{background.review_summary.engines.slice(0,6).map(item=><span key={item.engine}>{item.engine} · {item.useful_share_pct}% ({item.reviewed} rated)</span>)}</div>}<small className="web-review-disclosure">These are your ratings of saved search links, not independent verification. A link marked useful still needs publisher review. A link found by multiple engines appears in each engine’s count.</small></section>}
    <details><summary>Useful leads across the archive</summary><p>Review your most recently rated useful links without loading older discovery pages. These are unverified search results.</p><button type="button" disabled={usefulBusy} onClick={()=>void loadUseful()}>{usefulBusy?'Loading…':usefulLeads?'Refresh useful leads':'Load useful leads'}</button>{usefulError&&<p role="alert">{usefulError}</p>}{usefulLeads&&<><label>Find a useful lead<input type="search" value={usefulQuery} onChange={event=>setUsefulQuery(event.target.value)} placeholder="Title, publisher or preview"/></label><p>{usefulLeads.filter(lead=>[lead.title,lead.site,lead.snippet].join(' ').toLocaleLowerCase().includes(usefulQuery.trim().toLocaleLowerCase())).length} matching · {usefulLeads.length} loaded, up to 1,000.</p><ul>{usefulLeads.filter(lead=>[lead.title,lead.site,lead.snippet].join(' ').toLocaleLowerCase().includes(usefulQuery.trim().toLocaleLowerCase())).map(lead=><li key={lead.id}>{lead.url?<a href={lead.url} target="_blank" rel="noreferrer">{lead.title} <ExternalLink size={12}/></a>:lead.title} <small>{lead.site} · rated {new Date(lead.reviewed_at).toLocaleDateString()}</small> {leadArticleSupport&&<button type="button" className="text-button" aria-expanded={usefulReader===lead.id} onClick={()=>setUsefulReader(current=>current===lead.id?'':lead.id)}>{usefulReader===lead.id?'Close reader':'Read in Folio'}</button>}{usefulReader===lead.id&&leadArticleSupport&&<SavedArticleReader id={lead.id} origin="lead" source={lead.site} excerpt={lead.snippet||''} title={lead.title} url={lead.url} jobs={jobs} aiReady={aiReady} onRefresh={onRefresh}/>}</li>)}</ul></>}</details>
    {background?.gdelt_source?.message&&<small className="web-next-run">GDELT: {background.gdelt_source.message}</small>}
    {backgroundError&&<small className="web-background-error" role="alert">{backgroundError}</small>}
   <SavedLeadSearch jobs={jobs} aiReady={aiReady} onRefresh={onRefresh} readerAvailable={leadArticleSupport===true} onLeadFound={id=>{if(leadArticleSupport!==true)void checkLeadArticleSupport(id);}}/>
   {(background?.items.length||0)>0&&<div className="web-saved-lead-controls"><label>Filter loaded leads<input type="search" value={savedLeadQuery} placeholder="Ticker, topic, publisher or search term" onChange={event=>{setSavedLeadQuery(event.target.value);setLeadFilter('all');setReviewFilter('all');setLeadLimit(LEADS_PER_PAGE);}}/></label><label>Order<select value={leadOrder} onChange={event=>{setLeadOrder(event.target.value as typeof leadOrder);setLeadLimit(LEADS_PER_PAGE);}}><option value="quality">Likely page type</option><option value="recent">Recently found again</option><option value="first">Newest first discovered</option></select></label><label>Search engine<select aria-label="Filter by search engine" value={engineFilter} onChange={event=>{setEngineFilter(event.target.value);setLeadFilter('all');setLeadLimit(LEADS_PER_PAGE);}}><option value="">All engines</option>{engines.map(engine=><option key={engine} value={engine}>{engine}</option>)}</select></label><label>Review<select value={reviewFilter} onChange={event=>{setReviewFilter(event.target.value as LeadReviewFilter);setLeadLimit(LEADS_PER_PAGE);}}><option value="all">All ratings</option><option value="unreviewed">Not rated</option><option value="useful">Useful</option><option value="wrong_match">Wrong match</option><option value="duplicate">Duplicate</option><option value="stale">Stale / broken</option></select></label><small>Filters cover {background?.items.length} loaded leads. Ticker and theme matches can reflect the query used to find a lead.</small></div>}
   {(background?.items.length||0)>0&&rankedLeads.length===0&&<p className="web-background-empty">No loaded leads match this search. Try another ticker, publisher or topic.</p>}
   {rankedLeads.length>0&&<><div className="web-lead-triage"><div role="group" aria-label="Filter discovery leads by likely page type">{(['all',...DISCOVERY_LEAD_CATEGORIES] as LeadFilter[]).filter(filter=>filter==='all'||filter===leadFilter||leadCounts[filter]>0).map(filter=>{const count=filter==='all'?engineLeads.length:leadCounts[filter];const label=filter==='all'?'All':discoveryLeadCategoryLabel(filter);return <button type="button" key={filter} aria-pressed={leadFilter===filter} onClick={()=>{setLeadFilter(filter);setLeadLimit(LEADS_PER_PAGE);}}>{label}<span>{count}</span></button>;})}</div><small>Labels are metadata-based guesses; they do not verify the publisher, story, date, or claims.</small></div>{filteredLeads.length===0&&<p className="web-background-empty">No leads match these filters. Adjust the page-type or review selection.</p>}<p className="web-lead-count">Showing {visibleLeads.length} of {filteredLeads.length} matching leads · {background?.items.length||0} loaded · {background?.count||0} saved total</p>{leadArticleSupport!==true&&<p role="status">{leadArticleSupport===null?'Checking article-reader support…':'Could not confirm article-reader availability. Check the monitor connection and try again; the selected lead may also be unavailable.'}{leadArticleSupport===false&&<> <button type="button" className="text-button" onClick={()=>void checkLeadArticleSupport()}>Check again</button></>}</p>}{visibleLeads.map(({lead,quality})=>{const url=lead.original_urls[0];const relatedResult=related[lead.id];return <article className="web-lead" key={lead.id}><div className="web-lead-meta"><span>{lead.site}</span><small className={`web-lead-quality web-lead-quality-${quality.category}`} title={quality.reason}>{quality.label}</small><small className={`web-lead-user-review ${lead.review_status||'unreviewed'}`}>{REVIEW_LABELS[lead.review_status||'unreviewed']}</small>{lead.article_read_status&&<small className={`web-lead-page-status ${lead.article_read_status}`} title={lead.article_read_message||LEAD_READ_LABELS[lead.article_read_status]}>{LEAD_READ_LABELS[lead.article_read_status]}</small>}<small>{lead.source_type.replaceAll('_',' ')}</small><small>Last found {new Date(lead.last_seen_at).toLocaleString()}</small></div>{url?<a href={url} target="_blank" rel="noreferrer">{lead.title}<ExternalLink size={12}/></a>:<strong className="web-lead-title">{lead.title}</strong>}<small className="web-lead-quality-reason">{quality.reason}</small>{lead.snippet&&<p>{lead.snippet}</p>}{lead.original_urls.length>1&&<div className="web-lead-links"><small>Other original result URLs:</small>{lead.original_urls.slice(1,5).map((other,index)=><a key={`${other}:${index}`} href={other} target="_blank" rel="noreferrer">{hostLabel(other)}<ExternalLink size={10}/></a>)}</div>}<div className="web-lead-context"><small>{lead.published_at?`Search result date: ${new Date(lead.published_at).toLocaleString()}`:lead.published_label||'Publication time not supplied by search result'}</small><small>{lead.symbols.length?`Ticker query: ${lead.symbols.join(', ')}`:lead.themes.length?`Theme query: ${lead.themes.join(', ')}`:'Search query'}{lead.queries.length?` · ${lead.queries.at(-1)}`:''}</small><small>Search engines: {lead.engines.filter(Boolean).join(', ')||'not provided'}</small></div><div className="web-lead-review"><div><strong>Your lead rating</strong><span>{reviewBusy===lead.id?'Saving…':REVIEW_LABELS[lead.review_status||'unreviewed']}</span></div><div role="group" aria-label={`Rate search lead: ${lead.title}`}>{REVIEW_CHOICES.map(choice=><button type="button" key={choice.status} aria-pressed={(lead.review_status||'unreviewed')===choice.status} disabled={Boolean(reviewBusy)} onClick={()=>void reviewLead(lead.id,(lead.review_status||'unreviewed')===choice.status?'unreviewed':choice.status)}>{choice.label}</button>)}{lead.review_status&&lead.review_status!=='unreviewed'&&<button type="button" className="web-review-clear" disabled={Boolean(reviewBusy)} onClick={()=>void reviewLead(lead.id,'unreviewed')}>Clear</button>}</div>{reviewErrors[lead.id]&&<small role="alert">{reviewErrors[lead.id]}</small>}<small>Ratings help measure search quality; even a useful link remains unverified.</small>{lead.article_read_message&&<small className="web-lead-auto-read-note" role="status">{lead.article_read_message}</small>}</div><div className="web-lead-related"><button type="button" disabled={Boolean(relatedBusy)} onClick={()=>void compareLead(lead.id)}><Search size={12}/>{relatedBusy===lead.id?'Comparing local coverage…':'Find related saved coverage'}</button>{relatedResult&&<div className="web-lead-related-results"><p>{relatedResult.message}</p>{relatedResult.items.map((match,index)=><a key={`${match.origin}:${match.id}:${index}`} href={match.url} target="_blank" rel="noreferrer"><span>{match.title}</span><small>{[match.symbol,match.source,match.published_at?new Date(match.published_at).toLocaleDateString():''].filter(Boolean).join(' · ')||'Saved Folio source'} <ExternalLink size={10}/></small></a>)}</div>}</div>{leadArticleSupport&&<SavedArticleReader id={lead.id} origin="lead" source={lead.site} excerpt={lead.snippet||''} title={lead.title} url={url} jobs={jobs} aiReady={aiReady} onRefresh={onRefresh}/>}</article>;})}{filteredLeads.length>visibleLeads.length&&<button type="button" className="web-lead-more" onClick={()=>setLeadLimit(limit=>limit+LEADS_PER_PAGE)}>Show next {Math.min(LEADS_PER_PAGE,filteredLeads.length-visibleLeads.length)} leads ({filteredLeads.length-visibleLeads.length} left)</button>}</>}
     {background?.has_more&&<button type="button" className="web-lead-more" disabled={olderBusy} onClick={()=>void loadOlderLeads()}>{olderBusy?<><RefreshCw size={12} className="spin"/>Loading older leads…</>:'Load older saved leads'}</button>}
     {!background?.items.length&&<p className="web-background-empty">{background?.source?.status==='paused'?'Search is paused after an access restriction. Use Refresh sources only after access is expected to work.':background?'No search leads have been saved yet; the first scheduled query runs on the next source cycle.':'Background discovery status is loading.'}</p>}
     {captureLead&&<div className="web-lead-capture"><label htmlFor="folio-lead-capture">Copy an existing saved search lead to Documents</label><div><select id="folio-lead-capture" value={captureLead.id} onChange={event=>setCaptureLeadId(event.target.value)}>{visibleLeads.map(({lead})=><option key={lead.id} value={lead.id}>{lead.symbols.length?`${lead.symbols.join(', ')} · `:''}{lead.title}</option>)}</select>{(()=>{const save=leadSaveState[`background:${captureLead.id}`];return <button type="button" className="web-lead-save" disabled={save?.status==='saving'||save?.status==='saved'} onClick={()=>void saveBackgroundLead(captureLead)}>{save?.status==='saving'?<><RefreshCw size={12} className="spin"/>Saving…</>:save?.status==='saved'?<><Check size={12}/>Saved in Documents</>:<><BookmarkPlus size={12}/>Save lead for research</>}</button>})()}</div><small>Folio copies the search preview, query context and original link. The document stays labeled unverified and creates no AI review or alert.</small>{leadSaveState[`background:${captureLead.id}`]?.message&&<small role={leadSaveState[`background:${captureLead.id}`].status==='error'?'alert':'status'}>{leadSaveState[`background:${captureLead.id}`].message}</small>}</div>}
    {background?.cap_reached&&<small className="web-background-limit" role="status">The saved-lead capacity limit is currently full; older leads may be removed before 90 days.</small>}
    <small className="web-background-limit">Keeps up to {background?.limit||25000} leads, normally for 90 days. The 1,000 most recently rated Useful are kept longer when possible. Search-result dates are index metadata; confirm dates and details on original publisher pages.</small>
   </div>
  </details>
 </section>;
}
export default withPanelBoundary(WebDiscovery, 'Web discovery');
