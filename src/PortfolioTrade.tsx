import {useRef,useState} from 'react';
import {request} from './api';
import type {Instrument} from './types';
import './portfolioActivitySummary.css';

type Trade={symbol:string;side:string;quantity:number;unit_price:number;fees:number;note:string;occurred_at:string;request_id:string};
export default function PortfolioTrade({instruments,onComplete}:{instruments:Instrument[];onComplete:()=>void}){
 const [symbol,setSymbol]=useState(''),[side,setSide]=useState('buy'),[quantity,setQuantity]=useState(''),[price,setPrice]=useState(''),[fees,setFees]=useState('0'),[note,setNote]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
 const pending=useRef<Trade|null>(null);const change=()=>{pending.current=null;};
 async function save(){if(!window.confirm(`Record completed ${side} of ${quantity} ${symbol} shares at $${price} each, with $${fees} in fees? This updates Folio only.`))return;setBusy(true);setError('');setMessage('');try{
  const payload=pending.current||{symbol,side,quantity:Number(quantity),unit_price:Number(price),fees:Number(fees),note,occurred_at:new Date().toISOString(),request_id:crypto.randomUUID()};pending.current=payload;
  await request('/api/portfolio/trade',payload);pending.current=null;setQuantity('');setPrice('');setFees('0');setNote('');setMessage('Trade recorded locally.');onComplete();
 }catch(e){setError((e as Error).message);}finally{setBusy(false);}}
 const eligible=instruments.filter(i=>i.verified&&i.status==='watching');
 return <details className="panel portfolio-activity-summary"><summary>Record a completed trade</summary>
  <p>This records an already completed trade in Folio. It does not place a brokerage order. It updates the saved position and records the cash movement; earlier cash and purchase history may be incomplete. Entries use the current time and cannot be backdated.</p>
  <div className="cash-entry"><label>Company<select value={symbol} onChange={e=>{change();setSymbol(e.target.value);}}><option value="">Choose company</option>{eligible.map(i=><option key={i.symbol} value={i.symbol}>{i.symbol} · {i.name}</option>)}</select></label>
   <label>Side<select value={side} onChange={e=>{change();setSide(e.target.value);}}><option value="buy">Buy</option><option value="sell">Sell</option></select></label>
   <label>Shares<input type="number" step="any" value={quantity} onChange={e=>{change();setQuantity(e.target.value);}}/></label>
   <label>Price per share<input type="number" step="any" value={price} onChange={e=>{change();setPrice(e.target.value);}}/></label>
   <label>Fees<input type="number" step="any" value={fees} onChange={e=>{change();setFees(e.target.value);}}/></label>
   <label>Note<input value={note} maxLength={500} onChange={e=>{change();setNote(e.target.value);}}/></label>
   <button className="button secondary" type="button" disabled={busy||!symbol||!quantity||!price||!fees||!Number.isFinite(Number(quantity))||!Number.isFinite(Number(price))||!Number.isFinite(Number(fees))||Number(quantity)<=0||Number(price)<=0||Number(fees)<0} onClick={()=>void save()}>Record trade</button></div>
  {error&&<p role="alert">{error}</p>}{message&&<p role="status">{message}</p>}
 </details>;
}
