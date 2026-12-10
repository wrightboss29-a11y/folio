import {useRef,useState} from 'react';
import {request} from './api';
import type {Instrument} from './types';

type Split={symbol:string;ratio:number;note:string;request_id:string};
export default function PortfolioSplit({instruments,onComplete}:{instruments:Instrument[];onComplete:()=>void}){
 const [symbol,setSymbol]=useState(''),[ratio,setRatio]=useState('2'),[note,setNote]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
 const pending=useRef<Split|null>(null);const change=()=>{pending.current=null;};
 const eligible=instruments.filter(i=>i.verified&&i.status==='watching'&&(i.position?.quantity||0)>0);
 const position=eligible.find(i=>i.symbol===symbol)?.position;const number=Number(ratio);
 async function save(){
  if(!window.confirm(`Apply a ${ratio}-for-1 split to ${symbol} in Folio? Verify it against your broker first.`))return;
  setBusy(true);setError('');setMessage('');try{
   const payload=pending.current||{symbol,ratio:number,note,request_id:crypto.randomUUID()};pending.current=payload;
   await request('/api/portfolio/splits',payload);pending.current=null;setMessage('Split recorded in Folio.');onComplete();
  }catch(e){setError((e as Error).message);}finally{setBusy(false);}
 }
 return <details className="panel portfolio-activity-summary"><summary>Record a stock split</summary>
  <p>Enter a split you have verified. Folio keeps total saved cost basis and fractional shares; it does not verify corporate actions, calculate cash in lieu, or change your brokerage account.</p>
  <div className="cash-entry"><label>Holding<select value={symbol} onChange={e=>{change();setSymbol(e.target.value);}}><option value="">Choose holding</option>{eligible.map(i=><option key={i.symbol} value={i.symbol}>{i.symbol} · {i.name}</option>)}</select></label>
   <label>New shares per old share<input type="number" step="any" min="0.000001" max="1000" value={ratio} onChange={e=>{change();setRatio(e.target.value);}}/></label>
   <label>Source or note<input maxLength={400} value={note} onChange={e=>{change();setNote(e.target.value);}}/></label>
   <button className="button secondary" type="button" disabled={busy||!symbol||!Number.isFinite(number)||number<0.000001||number>1000||number===1} onClick={()=>void save()}>Record split</button></div>
  <p>{position&&Number.isFinite(number)&&number>0?`${position.quantity} shares become ${position.quantity*number}; average cost changes from $${position.avg_cost} to $${(position.avg_cost/number).toFixed(4)} per share.`:'Choose a holding and ratio. Use 2 for a 2-for-1 split or 0.1 for a 1-for-10 reverse split.'}</p>
  {error&&<p role="alert">{error}</p>}{message&&<p role="status">{message}</p>}
 </details>;
}
