import {useState} from 'react';
import {request} from './api';
import './portfolioActivitySummary.css';

type Entry={id:string;symbol:string;action:string;before_quantity:number;before_avg_cost:number;after_quantity:number;after_avg_cost:number;occurred_at:string;source:string;note:string;can_reverse:boolean;reversed:boolean};
type Activity={started_at:string|null;items:Entry[];total:number;integrity:{ok:boolean;checked_rows:number}};
type Reconciliation={status:'matched'|'mismatch'|'integrity_failed'|'too_many_rows';activity_rows:number;symbols_checked:number;issue_count:number;issues:{kind:string;symbol:string}[];note:string;checked_at:string};
const num=(n:number)=>new Intl.NumberFormat('en-US',{maximumFractionDigits:6}).format(n);
const money=(n:number)=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:4}).format(n);

export default function PortfolioActivitySummary({onReverse}:{onReverse:()=>void}){
 const [data,setData]=useState<Activity|null>(null),[loading,setLoading]=useState(false),[error,setError]=useState('');
 const [audit,setAudit]=useState<Reconciliation|null>(null);
 async function load(){setLoading(true);setError('');try{setData(await request<Activity>('/api/portfolio/activity'));}catch(e){setError((e as Error).message);}finally{setLoading(false);}}
 async function reverse(item:Entry){if(!window.confirm(`Reverse the latest recorded ${item.action} for ${item.symbol}? This changes Folio's saved holding and cash movement, but does not place a brokerage order.`))return;setLoading(true);setError('');try{await request('/api/portfolio/trade/reverse',{id:item.id});onReverse();await load();}catch(e){setError((e as Error).message);}finally{setLoading(false);}}
 async function reconcile(){setLoading(true);setError('');try{setAudit(await request<Reconciliation>('/api/portfolio/activity/reconcile'));}catch(e){setError((e as Error).message);}finally{setLoading(false);}}
 return <details className="panel portfolio-activity-summary" onToggle={e=>{if(e.currentTarget.open&&!data&&!loading)void load();}}>
  <summary>Holding adjustment history</summary>
  <p>Opening balances reflect holdings saved when this history began; their purchase dates are unknown. Manual and CSV changes are adjustments, not verified trades.</p>
  <button className="button secondary" type="button" disabled={loading} onClick={()=>void load()}>{loading?'Loading…':'Refresh history'}</button>
  <button className="button secondary" type="button" disabled={loading} onClick={()=>void reconcile()}>Check holdings against history</button>
  {audit&&<section aria-live="polite"><p><strong>{audit.status==='matched'?'Saved holdings match history':audit.status==='integrity_failed'?'History integrity check failed':audit.status==='too_many_rows'?'History exceeds check limit':'Differences found'}</strong> · {audit.symbols_checked} companies checked · {audit.issue_count} issues · checked {new Date(audit.checked_at).toLocaleString()}.</p><p>{audit.note}</p>{audit.issues.map((issue,index)=><p key={index}>{issue.symbol} · {issue.kind.replaceAll('_',' ')}</p>)}</section>}
  {error&&<p role="alert">Could not load history: {error}</p>}
  {data&&<><p role="status">{data.integrity.ok?`Integrity check passed for ${data.integrity.checked_rows} entries.`:'Integrity check failed. Stop editing holdings and restore a verified backup.'} A hash check detects changes but does not prove authorship.</p>
   <p>Showing {data.items.length} of {data.total} entries{data.started_at?` since ${new Date(data.started_at).toLocaleString()}`:''}.</p>
   {data.items.map(item=><article key={item.id}><strong>{item.symbol} · {item.action==='opening'?'Opening balance':item.action==='adjustment'?(item.source==='csv_import'?'CSV adjustment':item.source==='trade_reversal'?'Trade reversal':'Manual adjustment'):item.action}{item.reversed?' · reversed':''}</strong><small>{new Date(item.occurred_at).toLocaleString()}</small><p>{num(item.before_quantity)} shares at {money(item.before_avg_cost)} → {num(item.after_quantity)} shares at {money(item.after_avg_cost)} average cost</p>{item.note&&<small>{item.note}</small>}{item.can_reverse&&<button type="button" className="button secondary" disabled={loading} onClick={()=>void reverse(item)}>Reverse recorded trade</button>}</article>)}
   {!data.items.length&&<p>No holding changes have been recorded yet.</p>}</>}
 </details>;
}
