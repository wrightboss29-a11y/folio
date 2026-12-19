import { useCallback, useEffect, useMemo, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { startVisibleInterval } from './visibleInterval';
import { Clock3, LoaderCircle, RefreshCw, Settings2 } from 'lucide-react';
import { request } from './api';
import { sampledTradeChange, uniqueIexTradeSeries, type IEXTradeHistory, type IEXTradePoint } from './iexPriceHistory';
import IEXMoveReview from './IEXMoveReview';
import './iex-history.css';

const dateTime=(value?:string|null)=>{
  if(!value)return 'not recorded';
  const date=new Date(value);
  return Number.isFinite(date.valueOf())?date.toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}):'time unavailable';
};
const money=(value:number)=>'$'+value.toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});

function IEXHistoryChart({symbol,configured,eligible=true,onOpenSettings,onOpenAISettings}:{symbol:string;configured:boolean;eligible?:boolean;onOpenSettings:()=>void;onOpenAISettings:()=>void}){
  const [history,setHistory]=useState<IEXTradeHistory|null>(null);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState('');
  const [days,setDays]=useState(7);
  const refresh=useCallback(async()=>{
    if(!eligible){setHistory(null);setLoading(false);return;}
    setLoading(true);setError('');
    try{setHistory(await request<IEXTradeHistory>(`/api/iex-prices/history?symbol=${encodeURIComponent(symbol)}&days=30`));}
    catch{setError('Saved IEX history could not be loaded.');}
    finally{setLoading(false);}
  },[symbol,eligible]);
  useEffect(()=>{if(!eligible)return;void refresh();return startVisibleInterval(()=>void refresh(),10*60*1000);},[refresh,eligible]);
  const samples=history?.samples||[];
  const points=useMemo(()=>uniqueIexTradeSeries(samples,days),[samples,days]);
  const change=sampledTradeChange(points);
  const prices=points.map(point=>point.price);
  const rawMin=prices.length?Math.min(...prices):0,rawMax=prices.length?Math.max(...prices):0;
  const padding=Math.max((rawMax-rawMin)*.12,rawMax*.002,.01),min=rawMin-padding,max=rawMax+padding;
  const firstTime=points[0]?.tradeTime,lastTime=points[points.length-1]?.tradeTime;
  const pointXY=(point:IEXTradePoint)=>({
    x:firstTime===lastTime?400:42+(point.tradeTime-firstTime!)/(lastTime!-firstTime!)*716,
    y:160-(point.price-min)/(max-min||1)*135,
  });
  const polyline=points.map(point=>{const p=pointXY(point);return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;}).join(' ');
  const lastCheck=samples[samples.length-1]?.checked_at;

  return <><section className="iex-history-panel" aria-labelledby="iex-history-title">
    <div className="panel-heading"><div><h3 id="iex-history-title">Sampled trade history</h3><p>Saved IEX trades across scheduled company checks.</p></div>
      {history&&<button className="text-button" onClick={()=>void refresh()} disabled={loading} aria-label={`Refresh ${symbol} sampled trade history`}>{loading?<LoaderCircle size={14} className="spin"/>:<RefreshCw size={14}/>}Refresh</button>}
    </div>
    <p className="iex-history-caveat"><Clock3 size={13}/> One exchange’s last trades, not consolidated quotes. Folio checks this source about every {history?Math.max(1,Math.round(history.sample_interval_seconds/3600)):2} hours; trade timestamps may be older.</p>
    {!eligible?<p className="iex-history-empty">Saved trade history is available only for confirmed active companies.</p>
      :error?<p className="iex-history-empty" role="alert">{error} <button className="text-button" onClick={()=>void refresh()} disabled={loading}>Retry</button></p>
      :loading&&!history?<p className="iex-history-empty" role="status"><LoaderCircle size={14} className="spin"/> Loading saved checks…</p>
      :!samples.length?<div className="iex-history-empty"><p>{configured?'No scheduled IEX trade checks are saved for this company yet.':'Connect an Alpaca account to start saving this company’s sampled trades.'}</p><button className="button secondary" onClick={onOpenSettings}><Settings2 size={14}/>{configured?'Open IEX settings':'Open Settings'}</button></div>
      :<>
        <div className="iex-history-toolbar" role="group" aria-label="Sampled trade history window">{[1,7,30].map(windowDays=><button type="button" key={windowDays} aria-pressed={days===windowDays} className={days===windowDays?'selected':''} onClick={()=>setDays(windowDays)}>{windowDays===1?'24h':`${windowDays}d`}</button>)}<span>{points.length} distinct trades</span></div>
        {points.length?<>
          <div className="iex-history-summary"><strong>{money(points[points.length-1].price)}</strong><span className={change===null?'':change>=0?'positive':'negative'}>{change===null?'Need two distinct trades for a change':`${change>=0?'+':''}${change.toFixed(2)}% across this window`}</span></div>
          {points.length>1?<div className="iex-history-plot-wrap"><svg viewBox="0 0 800 195" role="img" aria-label={`${symbol} sampled IEX trade prices over ${days===1?'24 hours':`${days} days`}`} preserveAspectRatio="none">
            {[0,1,2].map(index=>{const value=max-(max-min)*index/2,y=25+index*67.5;return <g key={index}><line x1="42" x2="758" y1={y} y2={y} className="iex-history-gridline"/><text x="4" y={y+4} className="iex-history-axis-label">{money(value)}</text></g>;})}
            <polyline points={polyline} className="iex-history-line" fill="none" strokeLinejoin="round" strokeLinecap="round"/>
            {points.filter((_,index)=>index===0||index===points.length-1||(points.length>12&&index%Math.ceil(points.length/12)===0)).map(point=>{const p=pointXY(point);return <circle key={`${point.tradeTime}:${point.checkTime}`} cx={p.x} cy={p.y} r="3" className="iex-history-point"><title>{`${money(point.price)} · trade ${dateTime(point.traded_at)} · checked ${dateTime(point.checked_at)}`}</title></circle>;})}
          </svg><div className="iex-history-axis-dates"><span>{dateTime(points[0].traded_at)}</span><span>{dateTime(points[points.length-1].traded_at)}</span></div></div>:<p className="iex-history-empty">Only one distinct trade appears in this window; there is not enough data to calculate a move.</p>}
          <p className="iex-history-last-check">Last saved check: {dateTime(lastCheck)} · latest trade: {dateTime(points[points.length-1].traded_at)}</p>
        </>:<p className="iex-history-empty">No distinct trade timestamps were recorded in this window. A recent check may have returned an older trade.</p>}
      </>}
  </section><IEXMoveReview symbol={symbol} samples={samples} onOpenAISettings={onOpenAISettings} enabled={eligible}/></>;
}
export default withPanelBoundary(IEXHistoryChart, 'Sampled trade history');
