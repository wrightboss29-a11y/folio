import { useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { request } from './api';
import { marketPriceFeedInfo } from './marketPriceFeed';
import TopOfBook from './TopOfBook';
import type { Bar, Instrument } from './types';
import './company-quote-preview.css';

const cache = new Map<string, { until:number; data:Promise<{bars:Bar[]}> }>();

export function QuotePreviewTarget({instrument,onOpen,children,className,title,label,style}:{
  instrument:Instrument;onOpen:(symbol:string)=>void;children:ReactNode;className?:string;title?:string;label?:string;style?:CSSProperties;
}) {
  const anchor=useRef<HTMLButtonElement>(null);
  const id=useId();
  const [hover,setHover]=useState(false);
  const [focus,setFocus]=useState(false);
  const [dismissed,setDismissed]=useState(false);
  const [position,setPosition]=useState<{left:number;top:number}|null>(null);
  const [bars,setBars]=useState<Bar[]>([]);
  const [loading,setLoading]=useState(false);
  const visible=(hover||focus)&&!dismissed;
  const quote=instrument.market_quote;
  const symbol=instrument.symbol;
  const feed=quote?.feed;
  const chartKey=symbol+':'+(feed||'daily');

  useEffect(()=>{
    if(!visible)return;
    let active=true;
    const timer=window.setTimeout(()=>{
      const element=anchor.current;
      if(!element)return;
      const rect=element.getBoundingClientRect();
      setPosition({left:Math.max(8,Math.min(rect.left,window.innerWidth-306)),top:rect.bottom+235<window.innerHeight?rect.bottom+6:Math.max(8,rect.top-230)});
      let entry=cache.get(chartKey);
      if(!entry||entry.until<Date.now()){
        const data=request<{bars:Bar[]}>(`/api/${feed?'intraday':'history'}/${encodeURIComponent(symbol)}`);
        entry={until:Date.now()+60000,data};
        cache.set(chartKey,entry);
        if(cache.size>48)cache.delete(cache.keys().next().value!);
        const cached=entry;
        void data.catch(()=>{if(cache.get(chartKey)===cached)cache.delete(chartKey);});
      }
      setLoading(true);
      void entry.data.then(value=>{if(active)setBars(value.bars);},()=>{if(active)setBars([]);})
        .finally(()=>{if(active)setLoading(false);});
    },220);
    const close=()=>{setPosition(null);setDismissed(true);};
    const escape=(event:KeyboardEvent)=>{if(event.key==='Escape')close();};
    window.addEventListener('keydown',escape);
    window.addEventListener('resize',close);
    window.addEventListener('scroll',close,true);
    return ()=>{
      active=false;window.clearTimeout(timer);
      window.removeEventListener('keydown',escape);
      window.removeEventListener('resize',close);
      window.removeEventListener('scroll',close,true);
    };
  },[visible,chartKey,feed,symbol]);

  const points=bars.slice(-32).map(bar=>bar.close).filter(Number.isFinite);
  const low=Math.min(...points), high=Math.max(...points);
  const price=quote?.close??instrument.quote?.close;
  const move=instrument.indicators.daily_pct;
  return <>
    <button type="button" ref={anchor} className={className} title={title} aria-label={label} style={style} aria-describedby={visible&&position?id:undefined}
      onPointerEnter={event=>{if(event.pointerType!=='touch'){setDismissed(false);setHover(true);}}}
      onPointerLeave={()=>{setHover(false);if(!focus)setPosition(null);}}
      onFocus={()=>{setDismissed(false);setFocus(true);}} onBlur={()=>{setFocus(false);if(!hover)setPosition(null);}}
      onClick={()=>{setDismissed(true);setPosition(null);onOpen(symbol);}}>{children}</button>
    {visible&&position&&createPortal(<div id={id} role="tooltip" className="company-quote-preview" style={position}>
      <strong>{symbol} · {instrument.name}</strong>
      <div><b>{price==null?'—':`$${price.toFixed(2)}`}</b> <span className={move==null?'':move>=0?'positive':'negative'}>{move==null?'':`${move>0?'+':''}${move.toFixed(2)}%`}</span></div>
      <TopOfBook quote={quote} compact/>
      {points.length>1?<svg viewBox="0 0 258 40" role="img" aria-label="Recent saved closing prices"><polyline fill="none" stroke="currentColor" strokeWidth="2" points={points.map((value,index)=>`${2+index*254/(points.length-1)},${high===low?20:37-(value-low)*34/(high-low)}`).join(' ')}/></svg>:<small>{loading?'Loading price history…':'No recent chart points saved'}</small>}
      <small>{feed?marketPriceFeedInfo(feed).clockLabel:'Daily price history'} · RSI {instrument.indicators.rsi14?.toFixed(1)||'—'} · 50-day avg {instrument.indicators.sma50?.toFixed(2)||'—'}</small>
      <small>Open for the full chart and company details</small>
    </div>,document.body)}
  </>;
}
