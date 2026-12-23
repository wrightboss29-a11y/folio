import { useEffect, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { request } from './api';

type Source = {status:string; message:string; last_success:string|null};
type Schedule = {next_run_at:string|null; failures:number; last_result_count:number};
type Discovery = {
  source?:Source|null; gdelt_source?:Source|null; google_source?:Source|null;
  state?:Schedule; gdelt_state?:Schedule; google_state?:Schedule;
};
const formatDate = (value?:string|null) => {
  const stamp = value ? Date.parse(value) : NaN;
  return Number.isFinite(stamp) ? new Date(stamp).toLocaleString() : 'Unavailable';
};

function DiscoveryStatus({ onOpen }: {onOpen:()=>void}) {
  const [data,setData]=useState<Discovery|null>(null);
  const [failed,setFailed]=useState(false);
  useEffect(()=>{
    let active=true, loading=false;
    const load=async()=>{
      if(loading)return;
      loading=true;
      try{
        const status=await request<Discovery>('/api/research/discovery?limit=1');
        if(active){setData(status);setFailed(false);}
      }catch{if(active)setFailed(true);}
      finally{loading=false;}
    };
    void load();
    const timer=window.setInterval(()=>{if(!document.hidden)void load();},30000);
    return ()=>{active=false;window.clearInterval(timer);};
  },[]);
  const providers=[
    {name:'Local SearXNG',source:data?.source,schedule:data?.state},
    {name:'GDELT',source:data?.gdelt_source,schedule:data?.gdelt_state},
    {name:'Google News RSS',source:data?.google_source,schedule:data?.google_state},
  ];
  return <section className="discovery-status" aria-label="Background news searches">
    <div className="news-source-view-header"><h3>Background news searches</h3><button className="text-button" onClick={onOpen}>Open Market feed</button></div>
    {failed&&<p role="status">{data?'Could not refresh. Showing the last available status.':'Discovery status is unavailable.'}</p>}
    {!data&&!failed&&<p role="status">Loading search status…</p>}
    {data&&<div className="discovery-status-grid">{providers.map(({name,source,schedule})=>{
      const label=source?.status==='ok'?'Working':source?.status==='paused'?'Paused':schedule?.failures?'Retry scheduled':source?.status==='error'?'Needs attention':'Waiting for a check';
      return <article key={name}>
        <strong>{name}</strong><p>{label}</p>
        <dl>
          <div><dt>Last success</dt><dd>{formatDate(source?.last_success)}</dd></div>
          <div><dt>Next eligible check</dt><dd>{formatDate(schedule?.next_run_at)}</dd></div>
          <div><dt>Last check’s candidates</dt><dd>{source ? schedule?.last_result_count ?? '—' : '—'}</dd></div>
        </dl>
        {source?.message&&<details><summary>Provider details</summary><p>{source.message}</p></details>}
      </article>;
    })}</div>}
  </section>;
}
export default withPanelBoundary(DiscoveryStatus, 'Background news searches');
