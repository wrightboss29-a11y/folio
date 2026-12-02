import { useEffect, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { ExternalLink, Layers3, RefreshCw, Sparkles } from 'lucide-react';
import type { EventItem, Instrument } from './types';
import { isRecentStory, mergeStorySymbols, trackedStorySymbols, marketReviewEligibility, matchesMarketSearch, marketStoryIdentity } from './marketStoryUtils';
import { displayAIError } from './aiError';
import { POWER_THEME_PATTERN, RATES_MARKETS_THEME_PATTERN } from './marketThemeFilters';

type MarketEvidence = {id:string;title:string;text:string;url:string;source:string;published_at:string;symbol:string;story_key?:string|null};
type Analysis = {facts:{quote:string;source_id:string}[];reasoning:{text:string;source_ids:string[]}[];uncertainties:string[];evidence:MarketEvidence[];model:string;node:string;scope_note?:string};
type Job = {id:string;label:string;status:string;story_key?:string|null;result:Analysis|null;error:string|null};
type Story = {id:string;autoId?:string;title:string;text:string;url:string;source:string;published_at:string;symbol:string;story_key?:string|null};
type WindowDays = 1 | 7 | 30;
type MarketScope = 'all' | 'tracked' | 'broad';
function inWindow(story:Story,end:number,days:WindowDays){const published=Date.parse(story.published_at);return Number.isFinite(published)&&published<=end&&published>end-days*86400000;}
const THEMES:[string,RegExp][]=[
 ['AI chips & semiconductor supply',/\b(ai chip|gpu|semiconductor|chipmaker|foundry|hbm|advanced packaging|wafer|chip design|nvidia|amd|arm holdings|broadcom|micron|tsmc|intel)\b/i],
 ['AI infrastructure & cloud',/\b(data cent(?:er|re)|hyperscal(?:e|er)|cloud computing|server|compute capacity|optical|networking|fiber|ai infrastructure|datacenter)\b/i],
 ['Power, energy & nuclear',POWER_THEME_PATTERN],
 ['Battery & solar',/\b(batter(?:y|ies)|solar|photovoltaic|energy storage)\b/i],
 ['Drones & unmanned aircraft',/\b(drones?|unmanned aircraft|unmanned aerial|autonomous aircraft)\b/i],
 ['Space & satellites',/\b(space industry|spaceflight|satellites?|rockets?|launch vehicle|orbital launch)\b/i],
 ['Humanoid & robotics',/\b(humanoid|robotics|robots?|industrial automation)\b/i],
 ['Rates, inflation & the economy',RATES_MARKETS_THEME_PATTERN],
 ['Earnings & corporate actions',/\b(earnings|quarterly results|guidance|revenue|acquisition|merger|takeover|partnership|chief executive|\bceo\b|\bcfo\b|restructur|layoff)\b/i],
 ['Policy, trade & regulation',/\b(congress|legislation|regulat|antitrust|tariff|export control|sanction|subsid|executive order|policy proposal|\bsec\b)\b/i],
 ['Geopolitics & supply chains',/\b(china|taiwan|ukraine|russia|iran|israel|middle east|trade restriction|supply chain|export ban|geopolit)\b/i],
];
function safeUrl(value:string){try{return new URL(value).protocol==='https:'?value:undefined;}catch{return undefined;}}
function formatDate(value:string){const date=new Date(value);return Number.isNaN(date.valueOf())?'Date unavailable':date.toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});}

function MarketCitations({ids,evidence}:{ids:string[];evidence:MarketEvidence[]}){
 const items=[...new Set(ids)].flatMap(id=>{const source=evidence.find(item=>item.id===id);return source?[source]:[];});
 if(!items.length)return null;
 return <span className="market-ai-citations">{items.map(item=>safeUrl(item.url)?<a href={safeUrl(item.url)} target="_blank" rel="noreferrer" key={item.id}>{item.source||item.title} ↗</a>:<small key={item.id}>{item.source||item.title}</small>)}</span>;
}

function MarketAnalysis({story,job,retry,enabled,ready,moment}:{story:Story;job?:Job;retry:(id:string)=>void;enabled:boolean;ready:boolean;moment:number}){
 const eligibility=marketReviewEligibility(story,moment);
 if(!job){
  const message=eligibility==='thin'?'Headline only or too little source text for automatic AI review.':eligibility==='old'?'Outside the automatic review window.':eligibility==='no-source'?'No market-source AI review is available for this item.':!enabled?'Automatic market AI review is off.':!ready?'Eligible for review; the local AI worker is unavailable.':'Eligible for local AI review when visible.';
  return <p className="market-ai-pending"><Sparkles size={13}/> {message}</p>;
 }
 if(job.status!=='ready'||!job.result)return <div className="market-ai-pending"><span><Sparkles size={13}/> {job.status==='error'?'Analysis needs attention.':`Local AI ${job.status}…`}</span>{job.error&&<><small>{displayAIError(job.error)}</small><button className="text-button" onClick={()=>retry(job.id)}>Retry <RefreshCw size={12}/></button></>}</div>;
 const result=job.result;
 return <section className="market-ai-result" aria-label="AI source summary"><div className="research-inline"><Sparkles size={13}/><strong>Local AI source summary</strong><small>{result.model}</small></div>
  {result.facts.slice(0,2).map((fact,n)=><blockquote key={n}><q>{fact.quote}</q><MarketCitations ids={[fact.source_id]} evidence={result.evidence}/></blockquote>)}
  {result.reasoning.length===0&&<small>No specific market link was supported by this excerpt.</small>}
  {result.reasoning.slice(0,2).map((point,n)=><div key={n}><p>{point.text}</p><MarketCitations ids={point.source_ids} evidence={result.evidence}/></div>)}
  {result.uncertainties.length>0&&<small>Uncertainty: {result.uncertainties.slice(0,2).join(' ')}</small>}
  <small>{result.scope_note||'Based on the saved excerpt only; not the full article.'}</small>
 </section>;
}

function MarketThemes({news,evidence,instruments,aiEnabled,autoEnabled,aiReady,busy,jobs,onAnalyze,onRetry}:{news:EventItem[];evidence:MarketEvidence[];instruments:Instrument[];aiEnabled:boolean;autoEnabled:boolean;aiReady:boolean;busy:boolean;jobs:Job[];onAnalyze:()=>void;onRetry:(id:string)=>void}){
 const [query,setQuery]=useState('');
 const [windowDays,setWindowDays]=useState<WindowDays>(7);
 const [marketScope,setMarketScope]=useState<MarketScope>('all');
 const [aiReadyOnly,setAiReadyOnly]=useState(()=>{try{const saved=localStorage.getItem('folio-market-ai-ready-only');return saved===null?false:saved==='true';}catch{return false;}});
 const [visibleCounts,setVisibleCounts]=useState<Record<string,number>>({});
 const moment=Date.now();
 const previousEnd=moment-windowDays*86400000;
 const windowLabel=windowDays===1?'24 hours':`${windowDays} days`;
 const verified=new Set(instruments.filter(item=>item.verified && item.status==='watching').map(item=>item.symbol));
 const merged=new Map<string,Story>();
 for(const event of news){
  if(event.kind==='filing'&&!/filed (?:8-K|10-Q|10-K|6-K|20-F)/i.test(event.title))continue;
  const story:Story={id:event.id,title:event.title,text:event.summary||event.title,url:event.url,source:event.source,published_at:event.published_at,symbol:event.symbol,story_key:event.story_key};
  if(!isRecentStory(story.published_at,moment,60))continue;
  const key=marketStoryIdentity(story),prior=merged.get(key);
  merged.set(key,prior?{...prior,symbol:mergeStorySymbols(prior.symbol,story.symbol),text:prior.text||story.text}:story);
 }
 for(const item of evidence||[]){
  if(!isRecentStory(item.published_at,moment,60))continue;
  const story:Story={...item,autoId:item.id,text:item.text||item.title};
  const key=marketStoryIdentity(story),prior=merged.get(key);
  merged.set(key,prior?{...story,symbol:mergeStorySymbols(prior.symbol,story.symbol),text:story.text||prior.text}:story);
 }
 const stories=[...merged.values()].sort((a,b)=>b.published_at.localeCompare(a.published_at));
 const recentCount=stories.filter(story=>isRecentStory(story.published_at,moment,1)).length;
 const inScope=(story:Story)=>{const linked=trackedStorySymbols(story.symbol,verified).length>0;const linkedMatch=marketScope==='all'||(marketScope==='tracked'?linked:!linked);return linkedMatch&&(!aiReadyOnly||marketReviewEligibility(story,moment)==='eligible');};
 const scopeNote=aiReadyOnly?'Shows only recent items with a substantive excerpt from a connected feed. This marks review eligibility, not completed AI analysis; review may find no supported explanation.':marketScope==='tracked'?'Tracked links mean an explicit verified company or ticker mention, not proof of exposure or price impact.':marketScope==='broad'?'Broad coverage has no verified tracked-ticker mention; it may still affect several companies.':'Use Tracked names for explicit watchlist mentions or Broad market for items without one.';
 const matchingStories=stories.filter(story=>inWindow(story,moment,windowDays)&&inScope(story)&&matchesMarketSearch(story,query));
 useEffect(()=>{try{localStorage.setItem('folio-market-ai-ready-only',String(aiReadyOnly));}catch{/* This preference is optional. */}},[aiReadyOnly]);
 const matchingPreviousStories=stories.filter(story=>inWindow(story,previousEnd,windowDays)&&inScope(story)&&matchesMarketSearch(story,query));
 const patterns:[string,RegExp|null][]=[...THEMES,['Other market coverage',null]];
 const inTheme=(story:Story,pattern:RegExp|null)=>pattern?pattern.test(`${story.title} ${story.text}`):!THEMES.some(([,theme])=>theme.test(`${story.title} ${story.text}`));
 const coverageShifts=patterns.map(([label,pattern])=>{
  const current=matchingStories.filter(story=>inTheme(story,pattern)).length;
  const previous=matchingPreviousStories.filter(story=>inTheme(story,pattern)).length;
  return {label,current,previous,delta:current-previous};
 }).filter(item=>item.delta!==0).sort((a,b)=>Math.abs(b.delta)-Math.abs(a.delta)||b.current-a.current).slice(0,5);
 const groups=patterns.map(([label,pattern])=>{
  const items=matchingStories.filter(story=>inTheme(story,pattern));
  const previousItems=matchingPreviousStories.filter(story=>inTheme(story,pattern));
  const symbols=[...new Set(items.flatMap(story=>trackedStorySymbols(story.symbol,verified)))].sort();
  return {label,items,symbols,previousCount:previousItems.length};
 }).filter(group=>group.items.length);
 const windowStories=stories.filter(story=>inWindow(story,moment,windowDays)&&inScope(story));
 return <div className="market-themes"><section className="panel market-themes-intro"><div className="market-themes-icon"><Layers3 size={20}/></div><div><div className="eyebrow">{windowDays===1?'24-HOUR':windowDays===7?'SEVEN-DAY':'30-DAY'} SOURCE COVERAGE</div><h2>What the connected feeds are talking about.</h2><p>Rule-based topic grouping organizes recent saved headlines and releases. The feed window can be incomplete. Counts show saved source activity, not independent confirmation, sentiment, importance, or market impact.</p><small>Fresh, substantive market excerpts are queued at startup. Scroll to a story for its local AI summary.</small></div><span className="research-badge">{windowStories.length} linked items</span></section>
  <section className="panel market-brief-action"><div><div className="eyebrow">ONE-CLICK CROSS-SOURCE REVIEW</div><h3>Connect today’s news to your investing universe.</h3><p>Ask the local model to synthesize the past day’s company, AI, semiconductor, cloud, power and macro evidence. The report separates quoted facts from possible spillovers and uncertainty, with source links.</p><small>{recentCount} linked items in the last 24 hours · no buy or sell calls</small>{!aiEnabled&&<small className="market-brief-hint">Enable a local model in Reports → AI & connections to run this analysis for free on your computer.</small>}</div><button className="button primary" disabled={busy||!aiEnabled||recentCount===0} onClick={onAnalyze}><Layers3 size={15}/>{busy?'Preparing brief…':'Analyze today’s market & AI news'}</button></section>
  <section className="panel market-theme-search"><div className="market-window-control" role="group" aria-label="Market coverage time range">{([1,7,30] as WindowDays[]).map(days=><button type="button" key={days} aria-pressed={windowDays===days} onClick={()=>{setWindowDays(days);setVisibleCounts({});}}>{days===1?'24 hours':`${days} days`}</button>)}</div><div className="market-window-control" role="group" aria-label="Market coverage scope">{([{id:'all',label:'All coverage'},{id:'tracked',label:'Tracked names'},{id:'broad',label:'Broad market'}] as {id:MarketScope;label:string}[]).map(scope=><button type="button" key={scope.id} aria-pressed={marketScope===scope.id} onClick={()=>{setMarketScope(scope.id);setVisibleCounts({});}}>{scope.label}</button>)}<button type="button" aria-pressed={aiReadyOnly} onClick={()=>{setAiReadyOnly(value=>!value);setVisibleCounts({});}}>AI-ready excerpts</button></div><label htmlFor="market-theme-query">Search {windowLabel} market coverage</label><input id="market-theme-query" type="search" value={query} onChange={event=>{setQuery(event.target.value);setVisibleCounts({});}} placeholder="Search company, ticker, topic or source…"/><small>{matchingStories.length} linked items in this period · {matchingPreviousStories.length} in the previous {windowLabel} · a story can appear in more than one theme</small><small>{scopeNote}</small></section>
  <section className="panel market-pulse" aria-label="Change in saved news coverage"><header><div><div className="eyebrow">SOURCE ACTIVITY · NOT PRICE ACTION</div><h3>What changed in the feeds?</h3><p>Compares saved-story counts in adjacent windows using the same filters; new feeds and backfilled stories can shift the counts.</p></div><span className="research-badge">{windowLabel}</span></header>{coverageShifts.length?<div className="market-pulse-list">{coverageShifts.map(item=><article key={item.label}><span className={`market-pulse-change ${item.delta>0?'more':'less'}`}>{item.delta>0?'More saved stories':'Fewer saved stories'} <b>{item.delta>0?'+':''}{item.delta}</b></span><strong>{item.label}</strong><small>{item.current} this window · {item.previous} previous</small></article>)}</div>:<p className="market-pulse-empty">No change in saved story counts between these windows.</p>}<small>Feed activity does not establish sentiment, importance, a catalyst, or stock-price impact.</small></section>
  {groups.length?groups.map(group=><section className="panel market-theme-card" key={group.label}><header><div><h3>{group.label}</h3><p>{group.items.length} linked {group.items.length===1?'item':'items'} · {group.previousCount} in the previous {windowLabel}</p>{group.symbols.length?<div className="market-theme-symbols"><small>Tracked tickers linked</small>{group.symbols.map(symbol=><span className="research-badge" key={symbol}>{symbol}</span>)}</div>:<p className="market-theme-unmapped">No tracked company was explicitly matched in these items.</p>}</div><span className="research-badge">{group.items.length}</span></header><div className="market-theme-stories">{group.items.slice(0,visibleCounts[group.label]||5).map(story=>{const marketJob=story.autoId?jobs.find(x=>x.id===`auto-market:${story.autoId}`):undefined;const sameStory=story.story_key?jobs.filter(x=>x.story_key===story.story_key):[];const job=marketJob?.status==='ready'?marketJob:sameStory.find(x=>x.status==='ready')||marketJob||sameStory[0];return <article data-auto-id={autoEnabled&&aiReady&&(!job||job.status==='queued')&&marketReviewEligibility(story,moment)==='eligible'?story.autoId:undefined} key={`${group.label}-${story.id}`}><div className="research-inline"><span className="research-badge">{story.symbol||story.source}</span><small>{formatDate(story.published_at)}</small></div><a href={safeUrl(story.url)} target="_blank" rel="noreferrer">{story.title}<ExternalLink size={13}/></a><p>{story.source}</p><MarketAnalysis story={story} job={job} retry={onRetry} enabled={autoEnabled} ready={aiReady} moment={moment}/></article>;})}</div>{group.items.length>(visibleCounts[group.label]||5)&&<button className="text-button market-theme-more" onClick={()=>setVisibleCounts(current=>({...current,[group.label]:(current[group.label]||5)+20}))}>Show more {group.label} stories · {group.items.length-(visibleCounts[group.label]||5)} remaining</button>}</section>):<section className="panel research-empty"><Layers3 size={28}/><h3>{query?'No stories match this search.':'Waiting for source coverage.'}</h3><p>{query?'Try another company, ticker, topic or source.':'Connected publisher and official feeds will appear here as new items arrive. A quiet topic is not a claim that nothing happened.'}</p></section>}
 </div>;
}
export default withPanelBoundary(MarketThemes, 'Market themes');
