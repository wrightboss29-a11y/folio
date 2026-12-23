import { useEffect, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { startVisibleInterval } from './visibleInterval';
import { ArrowRight, LoaderCircle, Sparkles } from 'lucide-react';
import { request } from './api';
import { aiReadiness, type AIWorkerStatus } from './aiReadiness';
import { screenUnsupportedLeadershipCauses } from './newsQuality';

type Job={id:string;label:string;status:string;result:{facts:{quote:string;source_id:string}[];reasoning:{text:string;source_ids:string[]}[];uncertainties?:string[];evidence:{id:string;title:string;url:string;source:string}[];model:string;scope_note?:string}|null};
type Run={id:string;created_at:string;status:string;body:{title:string;analysis_job:string|null;analysis_note?:string;observations:string[];gaps:string[]}};
type ResearchState={config:{enabled:boolean;auto_analyze:boolean;model:string};jobs:Job[];pending_count?:number;runs?:Run[];ai?:AIWorkerStatus;runtime?:{managed:boolean}|null};
const safeSourceUrl=(value:string)=>{try{return new URL(value).protocol==='https:'?value:undefined;}catch{return undefined;}};

function StartupResearch({onNews,onReports,active=true}:{onNews:()=>void;onReports:()=>void;active?:boolean}){
 const [state,setState]=useState<ResearchState|null>(null);
 const [startupReason,setStartupReason]=useState('');
 useEffect(()=>{let active=true,retryTimer=0;const refresh=()=>void request<ResearchState>('/api/research/overview').then(x=>{if(active)setState(x)}).catch(()=>{});const requestBriefing=(attempt=0)=>void request<{result?:{reason?:string}}>('/api/research/startup-briefing',{}).then(x=>{if(!active)return;const reason=x.result?.reason||'';setStartupReason(reason);refresh();if(reason==='no-new-source-evidence'&&attempt<12)retryTimer=window.setTimeout(()=>requestBriefing(attempt+1),30000)}).catch(()=>{});refresh();requestBriefing();const stop=startVisibleInterval(refresh,30000);return()=>{active=false;stop();clearTimeout(retryTimer)}},[]);
 if(!active||!state)return null;
 const jobs=state.jobs;
 const running=state.pending_count??jobs.filter(j=>j.status==='queued'||j.status==='running').length;
 const readiness=state.ai?aiReadiness(state.config.enabled,state.config.model,state.ai):null;
 const waitingForWorker=state.config.enabled&&!!readiness&&readiness.label!=='Local AI ready';
 const briefing=state.runs?.find(r=>r.body?.title==='Market & AI briefing');
 const briefingJob=briefing?.body.analysis_job?jobs.find(j=>j.id===briefing.body.analysis_job):undefined;
 const briefingPending=!!briefingJob&&(briefingJob.status==='queued'||briefingJob.status==='running');
 const completedBriefing=briefingJob?.status==='ready'&&briefingJob.result?.reasoning?.length?briefingJob:undefined;
 const latest=jobs.find(j=>j.status==='ready'&&j.result?.reasoning?.length&&j.result.model===state.config.model)||jobs.find(j=>j.status==='ready'&&j.result?.reasoning?.length);
 if(!state.config.enabled&&!latest)return null;
 const featured=completedBriefing||(!briefingPending?latest:undefined);
 const screened=featured?.result?screenUnsupportedLeadershipCauses(featured.result):null;
 const citedIds=new Set([...(screened?.reasoning.flatMap(item=>item.source_ids)||[]),...(featured?.result?.facts.map(item=>item.source_id)||[])]);
 const citedSources=featured?.result?.evidence.filter(source=>citedIds.has(source.id)&&safeSourceUrl(source.url))||[];
 return <section className="panel startup-research"><div className="panel-heading"><div><div className="research-inline"><Sparkles size={17}/><h2>Local research</h2></div><p>{running?`${running} items ${waitingForWorker?'waiting for local AI':'in the analysis queue'}`:state.config.auto_analyze?'Automatic source review is watching your saved feeds':'Your recent source analysis'}</p></div><div className="tracking-actions"><button className="text-button" onClick={onNews}>Open company news <ArrowRight size={14}/></button><button className="text-button" onClick={onReports}>Full reports <ArrowRight size={14}/></button></div></div>{waitingForWorker&&!featured?<div className="startup-research-body"><strong>{briefingPending?'Market briefing is waiting for local AI':'Local analysis is waiting'}</strong><p>{readiness?.detail}</p><small>{state.runtime?.managed?'Folio checks the configured model drive and resources automatically; queued work is saved.':'Check the selected runtime in AI settings; queued work is saved.'}</small></div>:briefingPending?<div className="startup-research-body"><strong>Preparing a fresh market briefing</strong><p className="startup-research-wait"><LoaderCircle size={15} className="spin"/> Recent source evidence is in the local analysis queue.</p><small>{briefingJob?.result?.model||state.config.model} · The full source ledger stays available in Reports.</small></div>:featured?<div className="startup-research-body"><strong>{completedBriefing?'Latest market briefing':featured.label}</strong>{featured.result?.facts?.[0]&&<blockquote>“{featured.result.facts[0].quote}”</blockquote>}{screened?.reasoning[0]?<p>{screened.reasoning[0].text}</p>:screened?.hiddenCount?<p className="startup-research-warning">Folio hid {screened.hiddenCount} cause or conflict inference{screened.hiddenCount===1?'':'s'} because the supplied sources do not substantiate it.</p>:<p className="startup-research-muted">The saved review did not produce a supported implication.</p>}{featured.result?.uncertainties?.[0]&&<p><b>Uncertainty:</b> {featured.result.uncertainties[0]}</p>}{citedSources.length>0&&<div className="startup-research-sources"><b>Sources</b>{citedSources.map(source=><a key={source.id} href={safeSourceUrl(source.url)} target="_blank" rel="noreferrer">{source.source||source.title||'Open source'} ↗</a>)}</div>}<small>AI perspective · {featured.result?.model} · {featured.result?.scope_note||'Source excerpt only; review the linked evidence.'}{completedBriefing&&briefing&&` · Report ${new Date(briefing.created_at).toLocaleString()}`}</small>{briefing&&startupReason==='no-new-source-evidence'&&<small className="startup-briefing-note">No newer substantive source excerpts are available yet; headline-only stories stay out of automatic analysis.</small>}</div>:<p className="startup-research-wait"><LoaderCircle size={15} className="spin"/> Folio will surface saved results here as local analysis finishes.</p>}</section>;
}
export default withPanelBoundary(StartupResearch, 'Local research');
