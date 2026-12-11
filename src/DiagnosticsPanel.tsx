import {useCallback,useEffect,useRef,useState} from 'react';
import {request} from './api';
import './diagnostics.css';

type QueueMetrics={oldest_queued_seconds:number|null;oldest_running_seconds:number|null;completed_last_hour:number;completed_last_24h:number;errors_last_24h:number;blocked_last_24h:number;unavailable_last_24h:number};
type Queue={available:boolean;counts:Record<string,number>;metrics?:QueueMetrics};
type Worker={label:string;state:'running'|'stopped'|'paused'|'stalled'|'failing';cycle?:{active_seconds:number|null;since_completion_seconds:number|null;last_duration_seconds:number|null;consecutive_failures:number}|null};
type SourceGroup={label:string;total:number;ok:number;attention:number;other:number};
type Diagnostics={pipeline?:Record<string,Queue>;source_groups?:SourceGroup[];storage?:{label:string;free_bytes:number|null;state:'ok'|'low'|'unavailable'}[];workers?:Worker[];generated_at:string;network_monitoring_enabled:boolean;uptime_seconds:number|null;source_status_counts?:Record<string,number>;record_counts?:Record<string,number>;privacy:string};
type DiscoverySource={label:string;status:string;message:string;last_success:string|null;last_attempt:string|null};
type DiscoveryHealth={source:DiscoverySource|null;gdelt_source:DiscoverySource|null;google_source:DiscoverySource|null;state?:{next_run_at:string|null};gdelt_state?:{next_run_at:string|null};google_state?:{next_run_at:string|null}};

function formatTime(value:string|null|undefined){if(!value)return 'Not recorded';const time=new Date(value);return Number.isNaN(time.getTime())?'Unavailable':time.toLocaleString();}
function formatAge(value:number|null|undefined){if(value==null||!Number.isFinite(value))return 'None recorded';const seconds=Math.max(0,Math.floor(value));if(seconds<60)return `${seconds}s`;if(seconds<3600)return `${Math.floor(seconds/60)}m`;if(seconds<86400)return `${Math.floor(seconds/3600)}h ${Math.floor(seconds%3600/60)}m`;return `${Math.floor(seconds/86400)}d ${Math.floor(seconds%86400/3600)}h`;}
function tone(value:string):'good'|'warning'|'bad'|'neutral'{if(['ok','running','available','connected'].includes(value))return 'good';if(['partial','paused','waiting','setup','unavailable'].includes(value))return 'warning';if(['error','failed','failing','stalled','blocked','stopped','low'].includes(value))return 'bad';return 'neutral';}
function Status({value,label}:{value:string;label?:string}){return <span className={`diagnostics-status ${tone(value)}`}>{label||value}</span>;}
function count(counts:Record<string,number>|undefined,key:string){return counts?.[key]||0;}

function WorkerCard({worker}:{worker:Worker}){
 const cycle=worker.cycle;
 const timing=cycle?.active_seconds!=null?`Active ${formatAge(cycle.active_seconds)}`:cycle?.since_completion_seconds!=null?`Last completed ${formatAge(cycle.since_completion_seconds)} ago`:'No cycle recorded';
 return <article className="diagnostics-item"><div className="diagnostics-item-heading"><strong>{worker.label}</strong><Status value={worker.state}/></div><small>{timing}{cycle?.last_duration_seconds!=null?` · Last cycle ${formatAge(cycle.last_duration_seconds)}`:''}{cycle?.consecutive_failures?` · ${cycle.consecutive_failures} failed cycles`:''}</small></article>;
}

function QueueCard({id,queue}:{id:string;queue:Queue}){
 const metrics=queue.metrics;
 const isReads=id==='article_reads';
 const queued=count(queue.counts,'queued'),running=count(queue.counts,isReads?'reading':'running');
 const states=isReads?[
  ['Queued','queued'],['Reading','reading'],['Page saved','available'],['Blocked','blocked'],['Unavailable','unavailable'],['Errors','error'],['Cancelled','cancelled'],
 ] as const:[['Queued','queued'],['Running','running'],['Ready','ready'],['Errors','error']] as const;
 return <article className="diagnostics-queue-card">
  <div className="diagnostics-item-heading"><strong>{isReads?'Public article reads':'AI research jobs'}</strong><Status value={queue.available?'available':'unavailable'} label={queue.available?'Available':'Not available'}/></div>
  {queue.available?<>
   <div className="diagnostics-state-grid">{states.map(([label,key])=><div key={key}><span>{label}</span><strong>{count(queue.counts,key).toLocaleString()}</strong></div>)}</div>
   <div className="diagnostics-metric-line"><span>Oldest queued {isReads?'lead':'job'}</span><strong>{queued?(metrics?formatAge(metrics.oldest_queued_seconds):'Not available'):'No queued work'}</strong></div>
   <div className="diagnostics-metric-line"><span>Oldest currently running</span><strong>{running?(metrics?formatAge(metrics.oldest_running_seconds):'Not available'):'No active work'}</strong></div>
   <div className="diagnostics-metric-line"><span>Completed in the last hour / day</span><strong>{metrics?`${metrics.completed_last_hour} / ${metrics.completed_last_24h}`:'Not available'}</strong></div>
   <div className="diagnostics-metric-line"><span>{isReads?'Blocked / unavailable / errors':'Errors'} in the last day</span><strong>{metrics?(isReads?`${metrics.blocked_last_24h} / ${metrics.unavailable_last_24h} / ${metrics.errors_last_24h}`:`${metrics.errors_last_24h}`):'Not available'}</strong></div>
  </>:<p className="diagnostics-note">This monitor version does not expose this queue.</p>}
 </article>;
}

export default function DiagnosticsPanel({onOpenAnalysis,active=true}:{onOpenAnalysis:()=>void;active?:boolean}){
 const [data,setData]=useState<Diagnostics|null>(null),[busy,setBusy]=useState(false),[message,setMessage]=useState('');
 const [discovery,setDiscovery]=useState<DiscoveryHealth|null>(null),[discoveryUnavailable,setDiscoveryUnavailable]=useState(false);
 const inFlight=useRef(false);
 const refresh=useCallback(async()=>{
  if(inFlight.current)return;
  inFlight.current=true;setBusy(true);setMessage('');
  try{
   const [health,search]=await Promise.allSettled([request<Diagnostics>('/api/diagnostics'),request<DiscoveryHealth>('/api/research/discovery?limit=1')]);
   if(health.status==='fulfilled')setData(health.value);else setMessage('Health details could not be refreshed. The previous snapshot is kept when available.');
   if(search.status==='fulfilled'){setDiscovery(search.value);setDiscoveryUnavailable(false);}else{setDiscovery(null);setDiscoveryUnavailable(true);}
  }finally{inFlight.current=false;setBusy(false);}
 },[]);
 useEffect(()=>{
  if(!active)return;
  const refreshWhenVisible=()=>{if(document.visibilityState==='visible')void refresh();};
  refreshWhenVisible();
  const timer=window.setInterval(refreshWhenVisible,30000);
  document.addEventListener('visibilitychange',refreshWhenVisible);
  return()=>{window.clearInterval(timer);document.removeEventListener('visibilitychange',refreshWhenVisible);};
 },[active,refresh]);
 async function copy(){if(!data)return;try{await navigator.clipboard.writeText(JSON.stringify(data,null,2));setMessage('Redacted health snapshot copied. Review it before sharing.');}catch{setMessage('Clipboard unavailable on this device.');}}

 const workers=data?.workers||[];
 const groups=data?.source_groups||[];
 const running=workers.filter(worker=>worker.state==='running').length;
 const workerIssues=workers.filter(worker=>['stopped','stalled','failing'].includes(worker.state)).length;
 const sourceAttention=groups.reduce((total,group)=>total+group.attention,0);
 const research=data?.pipeline?.research_jobs;
 const reads=data?.pipeline?.article_reads;
 const discoveryRows=discovery?[
  [discovery.source,discovery.state],
  [discovery.gdelt_source,discovery.gdelt_state],
  [discovery.google_source,discovery.google_state],
 ] as const:[];

 return <section className="panel settings-panel diagnostics-panel">
  <div className="panel-heading"><div><h2>News pipeline & system health</h2><p>Monitor source collection, public-page reads, analysis queues, and background workers in one place.</p></div><button className="button secondary" type="button" disabled={busy} onClick={()=>void refresh()}>{busy?'Updating…':'Refresh now'}</button></div>
  <div className="settings-body diagnostics-body">
   <div className="diagnostics-live-line" role="status" aria-live="polite"><span>Refreshes every 30 seconds while this panel is open.</span><span>Last snapshot: {data?formatTime(data.generated_at):'Not loaded yet'}</span></div>
   {message&&<p className="diagnostics-message" role="status">{message}</p>}
   {data&&<>
    <div className="diagnostics-overview-grid">
     <article className="diagnostics-overview-card"><span>Monitor</span><strong>{data.network_monitoring_enabled?'Network checks on':'Network checks paused'}</strong><small>Uptime {data.uptime_seconds==null?'unavailable':formatAge(data.uptime_seconds)}</small><Status value={data.network_monitoring_enabled?'running':'paused'}/></article>
     <article className="diagnostics-overview-card"><span>Background workers</span><strong>{data.workers?`${running} / ${workers.length} running`:'Not reported'}</strong><small>{data.workers?(workerIssues?`${workerIssues} stopped, stalled, or failing`:'No worker failures reported'):'Update the monitor for worker status'}</small><Status value={!data.workers?'unavailable':workerIssues?'error':'available'} label={!data.workers?'Unavailable':workerIssues?'Needs review':'Reporting'}/></article>
     <article className="diagnostics-overview-card"><span>Recorded source groups</span><strong>{data.source_groups?`${groups.reduce((total,group)=>total+group.ok,0)} connected`:'Not reported'}</strong><small>{sourceAttention} partial, paused, or failed records</small><Status value={!data.source_groups?'unavailable':sourceAttention?'partial':'available'} label={!data.source_groups?'Unavailable':sourceAttention?'Review source states':'No recorded issues'}/></article>
     <article className="diagnostics-overview-card"><span>AI research queue</span><strong>{count(research?.counts,'queued').toLocaleString()} waiting</strong><small>Oldest updated {formatAge(research?.metrics?.oldest_queued_seconds)} ago</small><Status value={count(research?.counts,'error')?'error':'available'} label={count(research?.counts,'error')?'Errors saved':'Queue status'}/></article>
    </div>

    <section className="diagnostics-section"><div className="diagnostics-section-heading"><div><h3>Background workers</h3><p>Thread state and cycle timing; a running worker does not prove its source is reachable.</p></div></div><div className="diagnostics-card-grid">{workers.map(worker=><WorkerCard key={worker.label} worker={worker}/>)}</div></section>

    <section className="diagnostics-section"><div className="diagnostics-section-heading"><div><h3>Source coverage</h3><p>Attention counts include partial, paused, and failed sources; totals may include historical or disabled records.</p></div></div><div className="diagnostics-card-grid">{groups.map(group=><article className="diagnostics-item" key={group.label}><div className="diagnostics-item-heading"><strong>{group.label}</strong><Status value={group.attention?'partial':'available'} label={group.attention?`${group.attention} attention states`:'No recorded issues'}/></div><small>{group.total} recorded · {group.ok} connected · {group.other} waiting or other</small></article>)}</div></section>

    <section className="diagnostics-section"><div className="diagnostics-section-heading"><div><h3>Search and discovery services</h3><p>Provider status is based on its latest saved check. Scheduled retries may be delayed by backoff.</p></div></div>
     {discoveryRows.length?<div className="diagnostics-card-grid">{discoveryRows.map(([source,state],index)=>source?<article className="diagnostics-item" key={source.label}><div className="diagnostics-item-heading"><strong>{source.label}</strong><Status value={source.status}/></div><p>{source.message||'No status message.'}</p><small>Attempt {formatTime(source.last_attempt)} · Success {formatTime(source.last_success)} · Next {formatTime(state?.next_run_at)}</small></article>:<article className="diagnostics-item" key={index}><strong>Discovery source</strong><small>Status not recorded in this monitor version.</small></article>)}</div>:discoveryUnavailable?<p className="diagnostics-note">Discovery status is unavailable. This does not change queued work or saved source records.</p>:<p className="diagnostics-note">Loading discovery sources…</p>}
    </section>

    <section className="diagnostics-section"><div className="diagnostics-section-heading"><div><h3>Queue throughput and backlog</h3><p>Counts and recent outcomes are aggregate only. They do not confirm article completeness or analytical quality.</p></div></div><div className="diagnostics-card-grid diagnostics-queue-grid">{research&&<QueueCard id="research_jobs" queue={research}/>}{reads&&<QueueCard id="article_reads" queue={reads}/>}</div><p className="diagnostics-note">Research queue age uses the last queue update. Public-page queue age uses the lead’s first-seen time, not the exact time it entered the read queue. “Completed” means a saved ready analysis or an available public-page read.</p></section>

    <section className="diagnostics-section"><div className="diagnostics-section-heading"><div><h3>Storage reserves</h3><p>Folio checks these volumes when this snapshot refreshes.</p></div></div><div className="diagnostics-card-grid">{data.storage?.map(disk=><article className="diagnostics-item" key={disk.label}><div className="diagnostics-item-heading"><strong>{disk.label}</strong><Status value={disk.state} label={disk.state==='unavailable'?'Not detected':disk.state==='low'?'Below 1 GiB':'Reserve met'}/></div><small>{disk.free_bytes==null?'Free space unavailable':`${(disk.free_bytes/1024**3).toFixed(2)} GiB free`}</small></article>)}</div></section>

    <section className="diagnostics-section"><div className="diagnostics-section-heading"><div><h3>Saved record totals</h3><p>Database row counts only; no private record contents are exposed.</p></div></div><div className="diagnostics-card-grid diagnostics-record-grid">{[['Tracked instruments','instruments'],['Entered positions','positions'],['Saved alerts','alerts'],['Saved events','saved_events']].map(([label,key])=><article className="diagnostics-item" key={key}><strong>{label}</strong><small>{(data.record_counts?.[key]||0).toLocaleString()}</small></article>)}</div></section>

    <details className="diagnostics-privacy"><summary>What this snapshot contains</summary><p>It includes worker states, aggregate queue counts and timing, source-group counts, discovery-source status, storage, and record totals. The copied diagnostics object excludes ticker symbols, company names, source URLs, story text, alert contents, settings values, session tokens, API keys, filesystem paths, and contact details. Discovery-source messages are shown here but are not included in the copied snapshot.</p></details>
    <div className="button-row diagnostics-actions"><button className="button secondary" type="button" onClick={onOpenAnalysis}>Review analysis queue</button><button className="text-button" type="button" onClick={()=>void copy()} disabled={!data}>Copy redacted health snapshot</button></div>
   </>}
   {!data&&!busy&&<p className="diagnostics-note">Select Refresh now to load the monitor’s current health snapshot.</p>}
  </div>
 </section>;
}
