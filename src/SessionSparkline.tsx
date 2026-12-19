import { quoteSessionKey } from './marketBreadth';
import type { Bar } from './types';
import './session-sparkline.css';

type Status = 'idle' | 'loading' | 'ready' | 'stale' | 'error';

/** Intraday line for one session. Never draws a line without at least two saved points; always says why it is empty. */
export default function SessionSparkline({symbol,bars,session,status='ready',compact=false,sampled=false}:{symbol:string;bars:Bar[];session?:string;status?:Status;compact?:boolean;sampled?:boolean}) {
  const size=compact?' session-sparkline-compact':'';
  const latest=bars.map(bar=>quoteSessionKey(bar.date)).sort().at(-1);
  const day=session||latest||'';
  const byTime=new Map<string,Bar>();
  for(const bar of bars){
    const time=Date.parse(bar.date);
    if(quoteSessionKey(bar.date)===day&&Number.isFinite(time)&&Number.isFinite(bar.close)&&bar.close>0)byTime.set(bar.date,bar);
  }
  const points=[...byTime.values()].sort((a,b)=>Date.parse(a.date)-Date.parse(b.date));
  const empty=(text:string,detail:string,why?:string)=><small className={'session-sparkline-empty'+size} title={detail} role={status==='error'?'status':undefined}>{text}{why&&<span className="session-sparkline-why">{compact?': ':''}{why}</span>}</small>;
  if(points.length<2){
    if(!points.length&&(status==='loading'||status==='idle'))return empty('Loading intraday…','Waiting for saved minute bars');
    if(!points.length&&status==='error')return empty('Intraday could not load','The monitor did not return minute bars. The last saved line, if any, is not available.','monitor did not answer');
    return empty('No intraday data',!bars.length?`${symbol} has no saved minute bars`:points.length?`${symbol} has only one saved minute bar${day?` for ${day}`:''}`:`${symbol} has no saved minute bars for ${day||'this session'}`,!bars.length?'no minute bars saved':points.length?'only one bar saved':'none for this session');
  }
  const low=Math.min(...points.map(bar=>bar.close));
  const high=Math.max(...points.map(bar=>bar.close));
  const first=Date.parse(points[0].date),last=Date.parse(points[points.length-1].date);
  if(!Number.isFinite(first)||!Number.isFinite(last)||last<=first)return empty('No intraday data','Saved minute bars do not span a usable time range','bars span no time');
  const coordinates=points.map(bar=>`${4+(Date.parse(bar.date)-first)*112/(last-first)},${high===low?20:36-(bar.close-low)*32/(high-low)}`).join(' ');
  const change=(points[points.length-1].close/points[0].close-1)*100;
  const description=`${symbol} intraday prices on ${day}; ${points.length} ${sampled?'sampled':'saved'} points; ${change>=0?'+':''}${change.toFixed(2)} percent from first to last; range $${low.toFixed(2)} to $${high.toFixed(2)}${status==='stale'?'. The last refresh failed, so this line may be out of date':''}`;
  return <svg className={'session-sparkline'+size+' '+(points[points.length-1].close>=points[0].close?'up':'down')+(status==='stale'?' stale':'')} viewBox="0 0 120 40"
    role="img" aria-label={description}>
    <title>{description}</title>
    <path className="session-sparkline-grid" d="M2 12H118 M2 25H118"/>
    <polygon className="session-sparkline-area" points={`2,39 ${coordinates} 118,39`}/>
    <polyline points={coordinates}/>
  </svg>;
}
