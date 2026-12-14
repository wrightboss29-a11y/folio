import {useRef,useState} from 'react';
import {request} from './api';
import {formatUsd,toCents} from './portfolioMoney';
import './portfolioActivitySummary.css';

type CashItem={id:string;kind:string;amount:number;symbol:string|null;occurred_at:string;note:string;reversed:boolean;can_reverse:boolean};
type CashState={started_at:string|null;tracked_balance:number;items:CashItem[];basis:string};
type CashPayload={kind:string;amount:number;symbol:string;note:string;occurred_at:string;request_id:string};
type CashAudit={status:'matched'|'mismatch'|'too_many_rows';checked_rows:number;issue_count:number;issues:{kind:string;row_number:number|null}[];computed_balance?:number;recorded_balance?:number;note:string};
type DividendSummary={status:string;count:number;total:number|null;symbols:{symbol:string;count:number;total:number}[];invalid_records?:number;started_at:string|null};
const currency=(n:number)=>formatUsd(n); // cents-rounded: a float residue never reads -$0.00
export default function PortfolioCash(){
 const [data,setData]=useState<CashState|null>(null),[kind,setKind]=useState('deposit'),[amount,setAmount]=useState(''),[symbol,setSymbol]=useState(''),[note,setNote]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
 const pending=useRef<CashPayload|null>(null);
 const [audit,setAudit]=useState<CashAudit|null>(null);
 const [dividends,setDividends]=useState<DividendSummary|null>(null);
 async function load(){setBusy(true);setError('');try{setData(await request<CashState>('/api/portfolio/cash'));}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 async function save(){setBusy(true);setError('');setMessage('');try{
  const payload=pending.current||{kind,amount:Number(amount),symbol,note,occurred_at:new Date().toISOString(),request_id:crypto.randomUUID()};pending.current=payload;
  await request('/api/portfolio/cash',payload);pending.current=null;setAmount('');setNote('');setAudit(null);setDividends(null);setMessage('Cash entry saved.');setData(await request<CashState>('/api/portfolio/cash'));
 }catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 const change=()=>{pending.current=null;};
 async function check(){setBusy(true);setError('');try{setAudit(await request<CashAudit>('/api/portfolio/cash/reconcile'));}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 async function income(){setBusy(true);setError('');try{setDividends(await request<DividendSummary>('/api/portfolio/cash/dividends'));}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 async function reverse(item:CashItem){if(!window.confirm(`Reverse this recorded ${item.kind} of ${currency(item.amount)}? Folio will keep both entries for the audit history.`))return;setBusy(true);setError('');try{await request('/api/portfolio/cash/reverse',{id:item.id});setAudit(null);setDividends(null);setData(await request<CashState>('/api/portfolio/cash'));setMessage('Cash entry reversed.');}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 return <details className="panel portfolio-activity-summary" onToggle={e=>{if(e.currentTarget.open&&!data&&!busy)void load();}}><summary>Cash activity</summary>
  <p>Only cash you enter from the ledger start is tracked. The calculated movement total is not your brokerage cash balance; earlier cash is unknown.</p>
  {data&&<><p>Recorded cash movement total: <strong>{currency(data.tracked_balance)}</strong> · Ledger started {data.started_at?new Date(data.started_at).toLocaleString():'unknown'}</p>{toCents(data.tracked_balance)<0&&<p>The total is below zero: withdrawals, fees and purchases recorded since the ledger began are larger than the deposits recorded. Cash held before the ledger began is not known to Folio.</p>}
   <div className="cash-entry"><label>Type<select value={kind} onChange={e=>{change();setKind(e.target.value);}}>{['deposit','withdrawal','dividend','interest','fee','adjustment'].map(x=><option key={x} value={x}>{x}</option>)}</select></label>
    <label>Amount<input type="number" value={amount} step="any" onChange={e=>{change();setAmount(e.target.value);}}/></label>
    <label>Company ticker {kind==='dividend'?'(required)':'(optional)'}<input value={symbol} maxLength={32} onChange={e=>{change();setSymbol(e.target.value.toUpperCase());}}/></label>
    <label>Note<input value={note} maxLength={500} onChange={e=>{change();setNote(e.target.value);}}/></label>
    <button type="button" className="button secondary" disabled={busy||!amount||!Number.isFinite(Number(amount))||(kind!=='adjustment'&&Number(amount)<=0)||Number(amount)===0||(kind==='dividend'&&!symbol.trim())} onClick={()=>void save()}>Record cash entry</button></div>
   <p>For adjustments, enter a positive or negative amount. Other types use a positive amount.</p><button type="button" className="button secondary" disabled={busy} onClick={()=>void check()}>Check cash ledger</button> <button type="button" className="button secondary" disabled={busy} onClick={()=>void income()}>Summarize recorded dividends</button>
   {dividends&&<section aria-live="polite"><p><strong>Recorded dividends: {dividends.total==null?'Unavailable':currency(dividends.total)}</strong> · {dividends.count} entries {dividends.status==='partial'?'· some records could not be read':dividends.status==='complete'?'':'· summary unavailable'}</p><p>Only unreversed dividends recorded in Folio since the cash ledger began are included. Missing entries do not mean no payment was received.</p>{dividends.symbols.map(x=><p key={x.symbol}>{x.symbol} · {currency(x.total)} · {x.count} {x.count===1?'entry':'entries'}</p>)}</section>}
   {audit&&<section aria-live="polite"><p><strong>{audit.status==='matched'?'Ledger arithmetic matches':audit.status==='too_many_rows'?'Ledger is too large for this check':'Ledger inconsistencies found'}</strong> · {audit.checked_rows} entries checked · {audit.issue_count} issues.</p><p>{audit.note}</p>{audit.issues.map((issue,index)=><p key={index}>{issue.kind.replaceAll('_',' ')}{issue.row_number!=null?` · entry ${issue.row_number}`:''}</p>)}</section>}
   {data.items.map(item=><article key={item.id}><strong>{item.kind}{item.symbol?` · ${item.symbol}`:''} · {currency(item.amount)}{item.reversed?' · reversed':''}</strong><small>{new Date(item.occurred_at).toLocaleString()}{item.note?` · ${item.note}`:''}</small>{item.can_reverse&&<button type="button" className="button secondary" disabled={busy} onClick={()=>void reverse(item)}>Reverse cash entry</button>}</article>)}
   {!data.items.length&&<p>No cash entries yet.</p>}</>}
  {error&&<p role="alert">{error}</p>}{message&&<p role="status">{message}</p>}
 </details>;
}
