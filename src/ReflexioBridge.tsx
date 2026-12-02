import { useCallback, useEffect, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { startVisibleInterval } from './visibleInterval';
import { ArrowUpRight, CircleHelp, ExternalLink, LoaderCircle, RefreshCw, Sparkles } from 'lucide-react';
import { request } from './api';
import './reflexio-bridge.css';

type Run = {id:string;created_at:string;status:string;research_policy_id:string;entities:string[]};
type Connection = {state:'ready'|'starting'|'unavailable';worker_available:boolean;runs:Run[]};
type Report = {run_id:string;markdown:string;analytical_quality:string};
const statusLabel=(value:string)=>value.replaceAll('_',' ');
const timestamp=(value:string)=>{const date=new Date(value);return Number.isNaN(date.valueOf())?'Date unavailable':date.toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});};
const titleOf=(run:Run)=>run.entities.length?run.entities.join(', '):`Research run ${run.id.slice(0,8)}`;

function ReflexioBridge({compact=false}:{compact?:boolean}){
 const [connection,setConnection]=useState<Connection|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState(''),[report,setReport]=useState<Report|null>(null),[selected,setSelected]=useState('');
 const refresh=useCallback(async()=>{try{setConnection(await request<Connection>('/api/integrations/reflexio'));setError('');}catch(e){setError((e as Error).message);}finally{setLoading(false);}},[]);
 useEffect(()=>{let active=true;const poll=async()=>{if(!active)return;await refresh();};void poll();const stop=startVisibleInterval(poll,45000);return()=>{active=false;stop();};},[refresh]);
 async function openReport(id:string){setSelected(id);setReport(null);setError('');try{setReport(await request<Report>('/api/integrations/reflexio/report/'+encodeURIComponent(id)));}catch(e){setError((e as Error).message);}}
 const connected=connection?.state==='ready';
 if(compact)return <section className="reflexio-compact"><span className={'reflexio-pulse '+(connected?'online':'')}/><div><strong>Reflexio deep research</strong><small>{loading?'Checking local research…':connected?`${connection?.runs.length||0} recent runs · ${connection?.worker_available?'worker ready':'worker starting'}`:'Connects automatically when Reflexio is running'}</small></div><a className="text-button" href="http://127.0.0.1:8502" target="_blank" rel="noreferrer">Open <ArrowUpRight size={13}/></a></section>;
 return <section className="panel reflexio-bridge"><div className="panel-heading"><div><div className="research-inline"><Sparkles size={18}/><h2>Reflexio deep research</h2></div><p>Folio handles daily news and events. Reflexio’s deeper company research appears here when its local service is running.</p></div><span className={'reflexio-state '+(connected?'ready':'')}>{loading?'Checking':connected?'Connected':connection?.state==='starting'?'Starting':'Offline'}</span></div>
  {error&&<p className="reflexio-error" role="status">{error}</p>}
  {connection?.state==='unavailable'&&!loading&&<div className="reflexio-offline"><CircleHelp size={18}/><div><strong>Deep research will appear here automatically.</strong><p>Start Reflexio on this PC, then refresh. Folio checks for reports in the background and never starts a paid research run.</p></div></div>}
  <div className="reflexio-actions"><button className="button secondary" onClick={()=>void refresh()} disabled={loading}><RefreshCw size={14}/>Refresh status</button><a className="button primary" href="http://127.0.0.1:8502" target="_blank" rel="noreferrer">Open Reflexio <ExternalLink size={14}/></a></div>
  {!!connection?.runs.length&&<div className="reflexio-runs"><div className="reflexio-runs-title"><h3>Recent research</h3><span>{connection.runs.length}</span></div>{connection.runs.map(run=><article className="reflexio-run" key={run.id}><div className="reflexio-run-main"><strong>{titleOf(run)}</strong><small>{timestamp(run.created_at)} · {run.research_policy_id||'Research run'}</small></div><span className={'reflexio-run-status '+(run.status==='completed'?'complete':'')}>{statusLabel(run.status)}</span><button className="text-button" disabled={run.status!=='completed'&&run.status!=='partial'} onClick={()=>void openReport(run.id)}>View report <ArrowUpRight size={13}/></button></article>)}</div>}
  {report&&<article className="reflexio-report"><div className="reflexio-report-head"><div><h3>Research report</h3><small>Analytical quality: {statusLabel(report.analytical_quality)}</small></div><button className="text-button" onClick={()=>{setReport(null);setSelected('');}}>Close</button></div><pre>{report.markdown}</pre></article>}
  {!connection?.runs.length&&connected&&<p className="reflexio-empty">Reflexio is ready. Completed reports will show here after a research run.</p>}
  {selected&&!report&&!error&&<p className="reflexio-loading"><LoaderCircle size={15} className="spin"/>Loading accepted report…</p>}
  <p className="reflexio-footnote">Read-only connection · completed reports only · opening a report does not submit work or incur model costs.</p>
 </section>;
}
export default withPanelBoundary(ReflexioBridge, 'Reflexio deep research');
