import {useEffect,useState} from 'react';
import {request} from './api';
import type {Instrument} from './types';

type Limit={symbol:string;name:string;max_weight_pct:number;note:string};
type Observation={symbol:string;observed_date:string;price_date:string;weight_pct:number;max_weight_pct:number};
type Limits={items:Limit[];recent_breaches:Observation[];policy:string};
export default function PortfolioRiskLimits({instruments}:{instruments:Instrument[]}){
 const [data,setData]=useState<Limits|null>(null),[symbol,setSymbol]=useState(''),[percent,setPercent]=useState(''),[note,setNote]=useState(''),[busy,setBusy]=useState(false),[message,setMessage]=useState('');
 const eligible=instruments.filter(i=>i.verified&&i.status==='watching'&&(i.position?.quantity||0)>0);
 async function load(){setData(await request<Limits>('/api/portfolio/risk-limits'));}
 useEffect(()=>{let live=true;request<Limits>('/api/portfolio/risk-limits').then(d=>{if(live)setData(d);},()=>{if(live)setMessage('Could not load portfolio limits.');});return()=>{live=false;};},[]);
 async function save(){setBusy(true);setMessage('');try{const r=await request<{result:{status:string}}>('/api/portfolio/risk-limits',{symbol,max_weight_pct:Number(percent),note});await load();setMessage(r.result.status==='checked'?'Limit saved and checked.':`Limit saved; waiting for complete, aligned recent prices (${r.result.status.replaceAll('_',' ')}).`);}catch(e){setMessage((e as Error).message);}finally{setBusy(false);}}
 async function remove(ticker:string){setBusy(true);try{await request('/api/portfolio/risk-limits/'+encodeURIComponent(ticker),undefined,'DELETE');await load();setMessage('Limit removed. Earlier alerts remain in your inbox.');}catch(e){setMessage((e as Error).message);}finally{setBusy(false);}}
 return <details className="panel portfolio-activity-summary"><summary>Position weight alerts</summary><p>Choose a maximum share of your saved stock holdings. Folio checks daily closes only when every saved holding has an aligned, recent price. Cash, options, and assets not entered in Folio are excluded. These alerts do not place trades.</p>
  <div className="cash-entry"><label>Holding<select value={symbol} onChange={e=>setSymbol(e.target.value)}><option value="">Choose holding</option>{eligible.map(i=><option key={i.symbol} value={i.symbol}>{i.symbol} · {i.name}</option>)}</select></label><label>Maximum weight (%)<input type="number" min="0.1" max="100" step="0.1" value={percent} onChange={e=>setPercent(e.target.value)}/></label><label>Note<input maxLength={300} value={note} onChange={e=>setNote(e.target.value)}/></label><button type="button" className="button secondary" disabled={busy||!symbol||!Number.isFinite(Number(percent))||Number(percent)<0.1||Number(percent)>100} onClick={()=>void save()}>Save alert</button></div>
  {message&&<p role="status">{message}</p>}{data&&!data.items.length&&<small>No weight limits saved yet.</small>}{data?.items.map(item=><p key={item.symbol}><strong>{item.symbol} · {item.max_weight_pct}% maximum</strong>{item.note?` · ${item.note}`:''} <button type="button" className="text-button" disabled={busy} onClick={()=>void remove(item.symbol)}>Remove</button></p>)}
  {data?.recent_breaches.length? <div><strong>Recent recorded breaches</strong>{data.recent_breaches.slice(0,8).map(item=><p key={`${item.symbol}:${item.observed_date}`}>{item.symbol} · {item.weight_pct.toFixed(2)}% vs {item.max_weight_pct.toFixed(2)}% · close {item.price_date}</p>)}</div>:<small>No recorded breaches.</small>}
 </details>;
}
