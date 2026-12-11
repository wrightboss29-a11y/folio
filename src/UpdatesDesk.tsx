import { useEffect, useMemo, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { Activity, ArrowDownRight, ArrowRight, ArrowUpRight, BookOpen, CalendarDays, ExternalLink, Newspaper, RefreshCw, Search, ShieldAlert, TrendingUp } from 'lucide-react';
import type { Snapshot, Source } from './types';
import { sourceFreshness } from './sourceStatus';
import { formatEventDate, isCalendarEventInWindow } from './calendar';
import { marketPriceFeedInfo } from './marketPriceFeed';
import { Timestamp } from './Timestamp';
import './updates-desk.css';
import './watchlists-updates-polish.css';

type Scope='all'|'company'|'filing'|'macro';
const cleanUrl=(value:string)=>{try{const u=new URL(value);return u.protocol==='https:'?u.href:undefined;}catch{return undefined;}};
const date=(value:string)=>{const d=new Date(value);return Number.isFinite(d.getTime())?d.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}):'Date unavailable';};
const percent=(value:number|null|undefined)=>value==null||!Number.isFinite(value)?'—':`${value>0?'+':''}${value.toFixed(2)}%`;
const freshness=(source:Source,now:number)=>{const status=sourceFreshness(source,now);return status==='fresh'?'Fresh':status==='stale'?'Stale':status==='paused'?'Paused':status==='partial'?'Partial':status==='setup'?'Setup needed':status==='error'?'Needs attention':status==='retrying'?'Retrying':'Waiting for first check';};

function UpdatesDesk({data,busy,onRefresh,onNews,onAlerts,onEvents,onWatchlists,onMarketSettings}:{data:Snapshot;busy:boolean;onRefresh:()=>void;onNews:(symbol?:string)=>void;onAlerts:()=>void;onEvents:()=>void;onWatchlists:()=>void;onMarketSettings:()=>void}){
 const [scope,setScope]=useState<Scope>('all'),[windowDays,setWindowDays]=useState(7),[query,setQuery]=useState('');
 const [shown,setShown]=useState(30);
 useEffect(()=>setShown(30),[scope,windowDays,query]);
 const asOf=Date.parse(data.server_time),needle=query.trim().toLocaleLowerCase();
 const windowEvents=useMemo(()=>data.events.filter(event=>{
  if(event.occurs_at)return false;
  const stamp=Date.parse(event.published_at);return Number.isFinite(stamp)&&(!Number.isFinite(asOf)||stamp<=asOf)&&(!Number.isFinite(asOf)||stamp>=asOf-windowDays*86400000);
 }),[data.events,data.server_time,windowDays]);
 const items=useMemo(()=>windowEvents.filter(event=>{
  const kind=event.kind==='filing'?'filing':event.kind==='macro'||event.symbol==='MACRO'?'macro':'company';
  return(scope==='all'||scope===kind)&&(!needle||`${event.symbol} ${event.title} ${event.summary} ${event.source}`.toLocaleLowerCase().includes(needle));
 }).sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at)),[windowEvents,scope,needle]);
 const movers=useMemo(()=>data.instruments.filter(i=>i.status==='watching'&&i.verified&&i.quote&&i.indicators.daily_pct!=null)
  .slice().sort((a,b)=>Math.abs(b.indicators.daily_pct||0)-Math.abs(a.indicators.daily_pct||0)).slice(0,8),[data.instruments]);
 const sourceNow=Number.isFinite(asOf)?asOf:Date.now();
 const fresh=data.sources.filter(s=>freshness(s,sourceNow)==='Fresh').length;
 const attention=data.sources.filter(s=>['Needs attention','Partial','Setup needed','Paused','Stale','Retrying'].includes(freshness(s,sourceNow))).sort((a,b)=>{const rank=(s:Source)=>{const state=freshness(s,sourceNow);return state==='Needs attention'?0:state==='Stale'?1:state==='Partial'?2:state==='Retrying'?3:state==='Setup needed'?4:5;};return rank(a)-rank(b);}).slice(0,6);
 const upcoming=data.events.filter(e=>Number.isFinite(asOf)&&isCalendarEventInWindow(e,new Date(asOf),new Date(asOf+3650*86400000),data.settings.timezone)).slice().sort((a,b)=>Date.parse(a.occurs_at!)-Date.parse(b.occurs_at!)).slice(0,5);
 const unread=data.unread_alerts??data.alerts.filter(a=>!a.read_at&&(!a.snoozed_until||Date.parse(a.snoozed_until)<=asOf)).length;
 const verified=data.instruments.filter(i=>i.verified&&i.status==='watching').length;
 return <div className="updates-desk">
  <section className="updates-hero panel"><div><div className="eyebrow">YOUR SAVED MARKET ACTIVITY</div><h2>Recent changes, in one place.</h2><p>Company updates, filings, available price readings, alerts and source health from your Folio records. Nearby events and moves are context, not evidence of cause.</p></div><div className="updates-actions"><button className="button secondary" disabled={busy} onClick={onRefresh}><RefreshCw size={15}/>{busy?'Checking…':'Refresh sources'}</button><button className="button primary" onClick={()=>onNews()}><BookOpen size={15}/>Open News</button></div></section>
  <section className="updates-metrics" aria-label="Market activity summary">
   <button className="updates-metric" onClick={()=>onWatchlists()}><span>Tracked companies</span><strong>{verified}</strong><small>verified and watched</small></button>
   <button className="updates-metric" onClick={()=>onNews()}><span>Saved updates</span><strong>{windowEvents.length}</strong><small>within the last {windowDays} days</small></button>
   <button className="updates-metric" onClick={onAlerts}><span>Unread alerts</span><strong>{unread}</strong><small>not currently snoozed</small></button>
   <button className="updates-metric" onClick={()=>onMarketSettings()}><span>Source checks</span><strong>{fresh}<i> / {data.sources.length}</i></strong><small>recent successful checks</small></button>
  </section>
  <div className="updates-columns">
   <section className="panel updates-stream"><header className="updates-section-head"><div><div className="eyebrow">COMPANY AND MARKET SOURCES</div><h3>News and filings</h3><p>Saved source items only; headlines and ticker matches are not verified facts. Feed counts do not measure total coverage.</p></div><button className="text-button" onClick={()=>onNews()}>Full News archive <ArrowRight size={13}/></button></header>
    <div className="updates-controls"><label>Time window<select aria-label="Updates time window" value={windowDays} onChange={e=>setWindowDays(Number(e.target.value))}><option value={1}>24 hours</option><option value={7}>7 days</option><option value={30}>30 days</option></select></label><label>Source type<select aria-label="Updates source type" value={scope} onChange={e=>setScope(e.target.value as Scope)}><option value="all">All saved updates</option><option value="company">Company releases and news</option><option value="filing">SEC filings</option><option value="macro">Economic and market events</option></select></label><div className="updates-search"><Search size={14}/><input type="search" aria-label="Search updates" placeholder="Search saved updates…" value={query} onChange={e=>setQuery(e.target.value)}/></div></div>
    {items.length?items.slice(0,shown).map(event=><article className="updates-story" key={event.id}><div className="updates-story-meta"><span>{event.symbol}</span><span>{event.kind==='filing'?'SEC filing':event.kind==='macro'||event.symbol==='MACRO'?'Market event':'Company news'}</span><Timestamp value={event.published_at} source={event.source} now={sourceNow}>{date(event.published_at)}</Timestamp>{event.updated_since_read&&<b>Updated since read</b>}</div><a className="updates-story-title" href={cleanUrl(event.url)} target="_blank" rel="noreferrer">{event.title}<ExternalLink size={13}/></a><p>{event.summary ? `${event.summary.slice(0,320)}${event.summary.length>320?'…':''}` : 'No source excerpt saved. Open the original source for details.'}</p>{event.summary&&event.summary.length>320&&<details className="updates-full-excerpt"><summary>Read full saved excerpt</summary><p>{event.summary}</p></details>}<div className="updates-story-foot"><span>{event.source}</span>{event.symbol!=='MACRO'&&<button className="text-button" onClick={()=>onNews(event.symbol)}>Company coverage <ArrowRight size={12}/></button>}</div></article>):<div className="updates-empty"><Newspaper size={22}/><strong>No saved updates match these filters</strong><span>{windowEvents.length?'Try another time window or source type, or a different search.':`No saved updates in the last ${windowDays===1?'24 hours':windowDays+' days'}. Try another time window or refresh your connected sources.`}</span>{(query||scope!=='all'||windowDays!==7)&&<button type="button" className="text-button" onClick={()=>{setQuery('');setScope('all');setWindowDays(7);}}>Clear search and filters</button>}</div>}
    {items.length>shown&&<p className="updates-limit" role="status">Showing {shown} of {items.length} saved items. <button type="button" className="text-button" onClick={()=>setShown(count=>count+30)}>Show {Math.min(30,items.length-shown)} more</button> or open the News archive for additional filters.</p>}
   </section>
   <aside className="updates-aside">
    <section className="panel"><header className="updates-section-head"><div><div className="eyebrow">AVAILABLE PRICE DATA</div><h3>Largest daily moves</h3></div><TrendingUp size={17}/></header><p className="updates-note">Saved daily history or a connected quote. A price move alone does not explain why it happened.</p>{movers.length?movers.map(i=><button className="updates-mover" key={i.symbol} onClick={()=>onNews(i.symbol)}><span><b>{i.symbol}</b><small>{i.market_quote?`${marketPriceFeedInfo(i.market_quote.feed).clockLabel} · ${new Date(i.market_quote.timestamp).toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit'})}`:i.quote?.date?`Daily close · ${i.quote.date}`:'Price date unavailable'}</small></span><span className={(i.indicators.daily_pct||0)>=0?'positive':'negative'}>{(i.indicators.daily_pct||0)>=0?<ArrowUpRight size={13}/>:<ArrowDownRight size={13}/>} {percent(i.indicators.daily_pct)}</span></button>):<div className="updates-empty compact"><Activity size={18}/><strong>Price data unavailable</strong><span>Connect your price source in Settings to see dated moves.</span><button className="text-button" onClick={onMarketSettings}>Price settings <ArrowRight size={12}/></button></div>}</section>
    <section className="panel"><header className="updates-section-head"><div><div className="eyebrow">SOURCE HEALTH</div><h3>Coverage needs</h3></div><button className="text-button" onClick={onMarketSettings}>Manage <ArrowRight size={12}/></button></header>{attention.length?attention.map(source=><div className="updates-source" key={source.id}><span className={'updates-health-dot '+(source.status==='error'?'bad':source.status==='partial'||freshness(source,sourceNow)==='Stale'?'warn':'muted')}/><div><b>{source.label}</b><small>{freshness(source,sourceNow)}{source.last_success?<> · last success <Timestamp value={source.last_success} source={source.label} now={sourceNow}>{date(source.last_success)}</Timestamp></>:' · no successful check recorded'}</small><p>{source.message}</p></div></div>):<p className="updates-note">No mapped sources currently report a pause, setup need, partial result, or error. This does not guarantee complete coverage.</p>}</section>
    <section className="panel"><header className="updates-section-head"><div><div className="eyebrow">UP NEXT</div><h3>Confirmed dates</h3></div><button className="text-button" onClick={onEvents}>Calendar <ArrowRight size={12}/></button></header>{upcoming.length?upcoming.map(event=><a className="updates-agenda" href={cleanUrl(event.url)} key={event.id}><span><CalendarDays size={14}/>{formatEventDate(event,new Date(event.occurs_at!),data.settings.timezone)}</span><b>{event.symbol} · {event.title}</b><small>{event.source}</small></a>):<p className="updates-note">No future dated events are saved. The calendar may be incomplete.</p>}</section>
    <button className="updates-alert-callout" onClick={onAlerts}><ShieldAlert size={18}/><span><b>Review your alerts</b><small>{unread} unread alert{unread===1?'':'s'}</small></span><ArrowRight size={14}/></button>
   </aside>
  </div>
 </div>;
}
export default withPanelBoundary(UpdatesDesk, 'Updates');
