import { quoteSessionKey } from './marketBreadth';
import type { Bar } from './types';
import './session-sparkline.css';

export default function SessionSparkline({symbol,bars,session,sampled=false}:{symbol:string;bars:Bar[];session:string;sampled?:boolean}) {
  const byTime=new Map<string,Bar>();
  for(const bar of bars){
    const time=Date.parse(bar.date);
    if(quoteSessionKey(bar.date)===session&&Number.isFinite(time)&&Number.isFinite(bar.close)&&bar.close>0)byTime.set(bar.date,bar);
  }
  const points=[...byTime.values()].sort((a,b)=>Date.parse(a.date)-Date.parse(b.date));
  if(points.length<2)return <small className="session-sparkline-empty">Intraday chart unavailable</small>;
  const low=Math.min(...points.map(bar=>bar.close));
  const high=Math.max(...points.map(bar=>bar.close));
  const first=Date.parse(points[0].date),last=Date.parse(points[points.length-1].date);
  if(!Number.isFinite(first)||!Number.isFinite(last)||last<=first)return <small className="session-sparkline-empty">Intraday chart unavailable</small>;
  const coordinates=points.map(bar=>`${4+(Date.parse(bar.date)-first)*112/(last-first)},${high===low?20:36-(bar.close-low)*32/(high-low)}`).join(' ');
  const change=(points[points.length-1].close/points[0].close-1)*100;
  const description=`${symbol} intraday prices on ${session}; ${points.length} ${sampled?'sampled':'saved'} points; ${change>=0?'+':''}${change.toFixed(2)} percent from first to last; range $${low.toFixed(2)} to $${high.toFixed(2)}`;
  return <svg className={'session-sparkline '+(points[points.length-1].close>=points[0].close?'up':'down')} viewBox="0 0 120 40"
    role="img" aria-label={description}>
    <title>{description}</title>
    <path className="session-sparkline-grid" d="M2 12H118 M2 25H118"/>
    <polygon className="session-sparkline-area" points={`2,39 ${coordinates} 118,39`}/>
    <polyline points={coordinates}/>
  </svg>;
}
