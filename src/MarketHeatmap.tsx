import { useEffect, useMemo, useState } from 'react';
import { Download, RefreshCw } from 'lucide-react';
import { isFreshMarketSnapshot, quoteSessionKey } from './marketBreadth';
import { marketPriceFeedInfo } from './marketPriceFeed';
import { QuotePreviewTarget } from './CompanyQuotePreview';
import SessionSparkline from './SessionSparkline';
import { request } from './api';
import type { Bar, Instrument } from './types';
import './market-pulse.css';

const MARKET_ZONE = 'America/New_York';
const WINDOWS = {
  session: { label: 'Session change', metric: 'daily_pct' },
  week: { label: '5 sessions', metric: 'return5_pct' },
  month: { label: '21 sessions', metric: 'return21_pct' },
  quarter: { label: '63 sessions', metric: 'return63_pct' },
} as const;
type Window = keyof typeof WINDOWS;

export default function MarketHeatmap({ instruments, onCompany, defaultOpen = false, showSessionCharts = false }: {
  instruments: Instrument[];
  onCompany: (symbol: string) => void;
  defaultOpen?: boolean;
  showSessionCharts?: boolean;
}) {
  const [window,setWindow]=useState<Window>('session');
  const [group,setGroup]=useState('');
  const [query,setQuery]=useState('');
  const [sort,setSort]=useState<'ticker'|'largest'|'smallest'>('ticker');
  const [hideMissing,setHideMissing]=useState(false);
  const [expanded,setExpanded]=useState(defaultOpen);
  const [sessionCharts,setSessionCharts]=useState<{feed:string;bars:Record<string,Bar[]>;sampled:Record<string,boolean>}|null>(null);
  const [chartStatus,setChartStatus]=useState<'idle'|'loading'|'ready'|'error'>('idle');
  const [chartRefresh,setChartRefresh]=useState(0);
  const tracked=useMemo(()=>instruments.filter(item=>item.verified&&item.status==='watching'),[instruments]);
  const groups=[...new Set(tracked.flatMap(item=>item.groups))].sort();
  useEffect(()=>{
    if(!showSessionCharts||!expanded||window!=='session'||tracked.length===0){setChartStatus('idle');return;}
    let active=true;
    const symbols=tracked.map(item=>item.symbol).sort();
    const chunks=Array.from({length:Math.ceil(symbols.length/25)},(_,index)=>symbols.slice(index*25,(index+1)*25));
    const refresh=async()=>{
      setChartStatus('loading');
      try{
        const results=await Promise.all(chunks.map(batch=>request<{feed:string;bars:Record<string,Bar[]>;sampled?:Record<string,boolean>}>(`/api/market-screen/charts?${new URLSearchParams({symbols:batch.join(','),points:'80'})}`)));
        if(!active)return;
        const feeds=new Set(results.map(result=>result.feed));
        const bars=Object.assign({},...results.map(result=>result.bars));
        const sampled=Object.assign({},...results.map(result=>result.sampled||{}));
        setSessionCharts(feeds.size===1?{feed:results[0].feed,bars,sampled}:null);
        setChartStatus(feeds.size===1?'ready':'error');
      }catch{if(active)setChartStatus('error');}
    };
    void refresh();
    const timer=globalThis.setInterval(()=>{if(!document.hidden)void refresh();},60000);
    const visible=()=>{if(!document.hidden)void refresh();};
    document.addEventListener('visibilitychange',visible);
    return()=>{active=false;globalThis.clearInterval(timer);document.removeEventListener('visibilitychange',visible);};
  },[showSessionCharts,expanded,window,tracked,chartRefresh]);
  const metric=WINDOWS[window].metric;
  const readings=tracked.map(item=>{
    const quote=window==='session'?item.quote:item.daily_quote;
    const values=window==='session'?item.indicators:item.daily_indicators;
    const marketQuote=window==='session'?item.market_quote:null;
    const timestamp=marketQuote?.timestamp||quote?.date||'';
    const date=timestamp ? quoteSessionKey(timestamp,MARKET_ZONE) : '';
    const value=values?.[metric];
    const fresh=marketQuote?isFreshMarketSnapshot(marketQuote.timestamp,MARKET_ZONE,Date.now(),marketQuote.feed):false;
    const source=marketQuote?marketPriceFeedInfo(marketQuote.feed).clockLabel:quote?.source||'Daily close';
    const observedAt=marketQuote?new Date(marketQuote.timestamp).toLocaleTimeString('en-US',{timeZone:MARKET_ZONE,hour:'numeric',minute:'2-digit'}):quote?.date||'';
    return {item,date,source,value:typeof value==='number'&&Number.isFinite(value)?value:null,marketQuote,fresh,observedAt};
  });
  const latest=readings.map(row=>row.date).sort().at(-1)||'';
  const term=query.trim().toLocaleLowerCase();
  const rows=readings.filter(row=>(!group||row.item.groups.includes(group))&&(!term||`${row.item.symbol} ${row.item.name}`.toLocaleLowerCase().includes(term))&&(!hideMissing||row.date===latest&&row.value!=null));
  rows.sort((a,b)=>{
    if(sort==='ticker')return a.item.symbol.localeCompare(b.item.symbol);
    const av=a.date===latest?a.value:null,bv=b.date===latest?b.value:null;
    if(av==null)return 1;if(bv==null)return -1;
    return sort==='largest'?Math.abs(bv)-Math.abs(av):Math.abs(av)-Math.abs(bv);
  });
  const covered=rows.filter(row=>row.date===latest&&row.value!=null).length;
  const sessionReadings=window==='session'?rows.filter(row=>row.date===latest&&row.value!=null):[];
  const freshCount=sessionReadings.filter(row=>row.marketQuote&&row.fresh).length;
  const olderCount=sessionReadings.filter(row=>row.marketQuote&&!row.fresh).length;
  const closeCount=sessionReadings.filter(row=>!row.marketQuote).length;
  function exportView(){
    const quoteCell=(value:string|number|null|undefined)=>`"${String(value??'').replaceAll('"','""')}"`;
    const lines=[['Ticker','Company','Groups','Period','Market date','Return percent','Price source','Quote status'].map(quoteCell).join(',')];
    for(const row of rows){
      const reading=row.date===latest?row.value:null;
      const status=row.marketQuote?(row.fresh?'fresh snapshot':'older saved snapshot'):'daily close';
      lines.push([row.item.symbol,row.item.name,row.item.groups.join(' | '),WINDOWS[window].label,row.date,reading==null?'':reading.toFixed(4),row.source,status].map(quoteCell).join(','));
    }
    const url=URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;link.download=`folio-heatmap-${window}-${latest||'no-date'}.csv`;link.click();globalThis.setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <details className="group-trend-map market-heatmap" open={expanded} onToggle={event=>setExpanded(event.currentTarget.open)}>
    <summary>Watchlist heatmap</summary>
    <div className="market-heatmap-controls">
      <label>Period<select value={window} onChange={e=>setWindow(e.target.value as Window)}>
        {Object.entries(WINDOWS).map(([key,item])=><option key={key} value={key}>{item.label}</option>)}
      </select></label>
      <label>Watchlist group<select value={group} onChange={e=>setGroup(e.target.value)}>
        <option value="">All tracked companies</option>{groups.map(name=><option key={name}>{name}</option>)}
      </select></label>
      <label>Find company<input type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Ticker or name"/></label>
      <label>Order<select value={sort} onChange={e=>setSort(e.target.value as typeof sort)}><option value="ticker">Ticker A–Z</option><option value="largest">Largest move first</option><option value="smallest">Smallest move first</option></select></label>
      <label className="market-heatmap-missing"><input type="checkbox" checked={hideMissing} onChange={e=>setHideMissing(e.target.checked)}/>Hide names without a reading</label>
      <button type="button" onClick={()=>{setWindow('session');setGroup('');setQuery('');setSort('ticker');setHideMissing(false);}}>Reset</button>
      <button type="button" onClick={exportView}><Download size={14}/>Export view</button>
       <p>{covered} of {rows.length} with a reading{latest?` · ${latest} ET`:''}{window==='session'&&sessionReadings.length>0?` · ${freshCount} fresh · ${olderCount} older snapshots · ${closeCount} daily closes`:''}</p>
       {showSessionCharts&&window==='session'&&expanded&&<><button type="button" onClick={()=>setChartRefresh(value=>value+1)} disabled={chartStatus==='loading'}><RefreshCw size={13} className={chartStatus==='loading'?'spin':''}/>Refresh day charts</button><p className="heatmap-chart-status" role="status">{chartStatus==='loading'?'Loading saved minute bars…':chartStatus==='error'?'Day charts could not refresh; saved readings remain visible.':chartStatus==='ready'?`${rows.filter(row=>row.date===latest&&(!row.marketQuote||row.marketQuote.feed===sessionCharts?.feed)&&(sessionCharts?.bars[row.item.symbol]||[]).filter(bar=>quoteSessionKey(bar.date)===latest).length>=2).length} of ${rows.length} rows have same-session chart data; unavailable charts are labeled.`:'Day charts load when this view is open.'}</p></>}
    </div>
    <div className={`market-heatmap-tiles${showSessionCharts&&window==='session'&&expanded?' with-session-charts':''}`}>
      {rows.map(({item,date,source,value,marketQuote,fresh,observedAt})=>{
        const reading=date===latest?value:null;
        const tone=reading==null?'missing':reading===0?'flat':reading>0?'up':'down';
        const intensity=reading==null?0:Math.min(3,Math.floor(Math.abs(reading)/(window==='session'?2:6)));
        const text=reading==null?'—':`${reading>0?'+':''}${reading.toFixed(1)}%`;
        const freshness=marketQuote?(fresh?'fresh snapshot':'older saved snapshot'):'daily close';
        const detail=reading==null?'No comparable reading':`${source} · ${date} · ${freshness}${observedAt?` · ${observedAt} ET`:''}`;
        const bars=showSessionCharts&&window==='session'&&date===latest&&(!marketQuote||!sessionCharts||marketQuote.feed===sessionCharts.feed)?sessionCharts?.bars[item.symbol]||[]:[];
        return <QuotePreviewTarget key={item.symbol} instrument={item} className={`heatmap-tile heatmap-${tone} heatmap-level-${intensity}${showSessionCharts&&window==='session'&&expanded?' with-session-chart':''}`}
          title={detail}
          label={`${item.symbol}, ${item.name}, ${reading==null?'no comparable reading':`${text}, ${detail}`}`}
          onOpen={onCompany}><strong>{item.symbol}</strong><span>{text}</span>{showSessionCharts&&window==='session'&&expanded&&<SessionSparkline symbol={item.symbol} bars={bars} session={latest} sampled={!!sessionCharts?.sampled[item.symbol]}/>}</QuotePreviewTarget>;
      })}
    </div>
    {!rows.length&&<p className="group-trend-empty">No tracked companies match these heatmap filters.</p>}
    <small className="group-trend-note">Session change uses the latest saved snapshot or close. 5, 21 and 63-session returns use completed daily bars. Tiles use the same market date, and larger moves use stronger color.</small>
  </details>;
}
