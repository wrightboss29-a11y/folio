import { useMemo, useState, type KeyboardEvent } from 'react';
import { Download } from 'lucide-react';
import SessionSparkline from './SessionSparkline';
import { marketPriceFeedInfo, type MarketPriceFeed } from './marketPriceFeed';
import { barGeometry, buildSectorRows, describeSectorRow, filterSectorRows, formatChange, sectorBreakdownCsv, sortSectorRows, summarizeSectors, symmetricExtent } from './sectorBreakdown';
import type { SectorFilter, SectorRow, SectorSort } from './sectorBreakdown';
import { useSessionBars } from './useSessionCharts';
import { formatShortTime } from './marketTime';
import { overlaySectorBenchmarks } from './sectorBenchmarkRows';
import { fiveSessionRows } from './sectorPeriod';
import type { Instrument, SectorBenchmarkQuote } from './types';
import './market-breakdown.css';

const PREFS_KEY = 'folio-market-breakdown-v1';
const SORTS: SectorSort[] = ['strongest', 'weakest', 'sector', 'ticker'];
const FILTERS: SectorFilter[] = ['all', 'advancing', 'declining', 'with-data', 'missing'];

type Period = '1d' | '5d';
function readPrefs(): { sort: SectorSort; filter: SectorFilter; open: boolean; period: Period } {
  try {
    const raw = JSON.parse(localStorage.getItem(PREFS_KEY) || '{}');
    return { sort: SORTS.includes(raw.sort) ? raw.sort : 'strongest', filter: FILTERS.includes(raw.filter) ? raw.filter : 'all', open: raw.open !== false, period: raw.period === '5d' ? '5d' : '1d' };
  } catch { return { sort: 'strongest', filter: 'all', open: true, period: '1d' }; }
}

/**
 * Sector funds as bars of change from the previous close, on one scale around zero.
 * Only saved quotes and closes are used; a fund without a price gets an explicit row, never a bar.
 */
export default function MarketBreakdown({instruments,sectorBenchmarks,timeZone,feed,onCompany,onAddCompany,collapsible=false,quietSource=false}:{instruments:Instrument[];sectorBenchmarks?:SectorBenchmarkQuote[];timeZone:string;feed?:MarketPriceFeed;onCompany:(symbol:string)=>void;onAddCompany?:()=>void;collapsible?:boolean;/** Hide per-row source and time when they match the screen-wide status line; only exceptions are shown. */quietSource?:boolean}) {
  const [prefs,setPrefs]=useState(readPrefs);
  const update=(next:Partial<typeof prefs>)=>{
    const value={...prefs,...next};
    setPrefs(value);
    try{localStorage.setItem(PREFS_KEY,JSON.stringify(value));}catch{/* Preferences are optional. */}
  };
  const fiveDay=prefs.period==='5d';
  const rows=useMemo(()=>{const now=Date.now();const today=overlaySectorBenchmarks(buildSectorRows(instruments,timeZone,now,feed),sectorBenchmarks,timeZone,now,feed);return fiveDay?fiveSessionRows(today,instruments):today;},[instruments,sectorBenchmarks,timeZone,feed,fiveDay]);
  const summary=useMemo(()=>summarizeSectors(rows),[rows]);
  const extent=symmetricExtent(rows);
  const shown=useMemo(()=>sortSectorRows(filterSectorRows(rows,prefs.filter),prefs.sort),[rows,prefs.filter,prefs.sort]);
  const trackedSymbols=rows.filter(row=>row.state!=='not-tracked').map(row=>row.symbol);
  const charts=useSessionBars(trackedSymbols,{feed:rows.find(row=>row.feed)?.feed??undefined,enabled:trackedSymbols.length>0});
  const time=(stamp:string)=>formatShortTime(stamp,timeZone);
  const freshSnapshots=rows.filter(row=>row.basis==='snapshot'&&row.fresh).length;
  const snapshotRows=rows.filter(row=>row.basis==='snapshot').length;
  const closeRows=rows.filter(row=>row.basis==='daily-close').length;
  const sources=[...new Set(rows.flatMap(row=>row.feed?[marketPriceFeedInfo(row.feed).shortName]:[]))];

  function exportCsv(){
    const url=URL.createObjectURL(new Blob([sectorBreakdownCsv(shown,new Date().toISOString())],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;link.download=`folio-sector-breakdown-${summary.session||'no-prices'}.csv`;link.click();
    window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function onKeyDown(event:KeyboardEvent<HTMLDivElement>){
    const keys=['ArrowDown','ArrowUp','Home','End'];
    if(!keys.includes(event.key))return;
    const buttons=[...event.currentTarget.querySelectorAll<HTMLButtonElement>('button[data-sector-row]')];
    const at=buttons.indexOf(document.activeElement as HTMLButtonElement);
    if(at<0)return;
    event.preventDefault();
    const next=event.key==='Home'?0:event.key==='End'?buttons.length-1:Math.max(0,Math.min(buttons.length-1,at+(event.key==='ArrowDown'?1:-1)));
    buttons[next]?.focus();
  }

  const rowSource=(row:SectorRow)=>row.state!=='priced'?null:row.basis==='snapshot'
    ?(quietSource&&row.fresh?null:`${marketPriceFeedInfo(row.feed).shortName} · ${time(row.asOf!)}${row.fresh?'':' · older snapshot'}`)
    :`Daily close · ${row.asOf}`;
  const body=<>
    <div className="market-breakdown-heading"><div><div className="eyebrow">MARKET BREAKDOWN</div><h3>{fiveDay?'Sector funds, 5-session price return':'Sector funds, change from previous close'}</h3>
      <p>{summary.priced?`${fiveDay?'Daily bars through':'Market date'} ${summary.session} · ${summary.priced} of ${summary.total} sector funds ${fiveDay?'with a saved return':'priced'} · ${summary.advancing} up, ${summary.declining} down${summary.unchanged?`, ${summary.unchanged} unchanged`:''}${summary.average==null?'':` · equal-weight average ${formatChange(summary.average)}`}`:'No sector fund has a saved price to compare yet.'}</p>
      {summary.priced>1&&summary.strongest&&summary.weakest&&summary.strongest!==summary.weakest&&<p className="market-breakdown-extremes">Strongest: {summary.strongest.sector} ({summary.strongest.symbol}) {formatChange(summary.strongest.changePct)} · Weakest: {summary.weakest.sector} ({summary.weakest.symbol}) {formatChange(summary.weakest.changePct)}{fiveDay?' over 5 sessions':' today'}. A description of price moves, not a recommendation.</p>}
      {summary.priced>0&&<p className="market-breakdown-source">{[snapshotRows?`${snapshotRows} saved quote${snapshotRows===1?'':'s'}${sources.length?` (${sources.join(', ')})`:''}, ${freshSnapshots} within the freshness window`:'',closeRows?`${closeRows} daily close${closeRows===1?'':'s'}`:''].filter(Boolean).join(' · ')}</p>}</div>
      <div className="market-breakdown-controls">
        <div className="market-breakdown-period" role="group" aria-label="Change period">{(['1d','5d'] as const).map(value=><button type="button" key={value} aria-pressed={prefs.period===value} onClick={()=>update({period:value})} title={value==='1d'?'Change since the previous close':'Price return over the last 5 completed sessions, tracked funds only'}>{value==='1d'?'Today':'5 sessions'}</button>)}</div>
        <label>Order<select value={prefs.sort} onChange={event=>update({sort:event.target.value as SectorSort})}><option value="strongest">Strongest first</option><option value="weakest">Weakest first</option><option value="sector">Sector A–Z</option><option value="ticker">Ticker A–Z</option></select></label>
        <label>Show<select value={prefs.filter} onChange={event=>update({filter:event.target.value as SectorFilter})}><option value="all">All 11 funds</option><option value="advancing">Advancing</option><option value="declining">Declining</option><option value="with-data">With a price</option><option value="missing">Without a price</option></select></label>
        <button type="button" onClick={exportCsv} disabled={!shown.length} title="Save the rows shown as a CSV file"><Download size={13}/>CSV</button>
      </div></div>
    {summary.notTracked===rows.length&&<div className="market-breakdown-empty" role="status"><strong>No sector funds are on your tracked list</strong>
      <p>Folio only shows prices it has saved for companies you track. Add the sector funds (XLK, XLC, XLY, XLF, XLV, XLI, XLE, XLP, XLU, XLB, XLRE) as confirmed companies to see them here. Nothing is estimated in the meantime.</p>
      {onAddCompany&&<button type="button" className="button secondary" onClick={onAddCompany}>Add a company</button>}</div>}
    {summary.notTracked<rows.length&&<><div className="market-breakdown-legend" aria-hidden="true"><span><i className="loss"/>{fiveDay?'Negative return':'Below previous close'}</span><span><i className="gain"/>{fiveDay?'Positive return':'Above previous close'}</span><span><i className="axis"/>{fiveDay?'0% = 5 sessions earlier':'0% = previous close'}</span><span>Scale ±{extent}%</span></div>
    <div className={`market-breakdown-rows${fiveDay?' no-spark':''}`} role="list" aria-label="Sector funds" onKeyDown={onKeyDown}>
      {shown.map(row=>{
        const geometry=barGeometry(row.changePct,extent);
        const tone=geometry?.side??'none';
        const source=rowSource(row);
        const content=<>
          <span className="market-breakdown-name"><strong>{row.symbol}</strong><small>{row.sector}</small></span>
          <span className="market-breakdown-track" aria-hidden="true">{geometry&&<i className={`market-breakdown-bar ${tone}`} style={{width:`${geometry.widthPct/2}%`}}/>}</span>
          <span className={`market-breakdown-change ${tone}`}>{row.state==='priced'?formatChange(row.changePct):'No price data'}</span>
          {row.state==='not-tracked'
            ?<small className="market-breakdown-note">{row.reason}</small>
            :fiveDay?null:<span className="market-breakdown-spark"><SessionSparkline compact symbol={row.symbol} bars={charts.barsFor(row.symbol)} status={charts.statusFor(row.symbol)} session={row.session||undefined}/></span>}
          {row.state!=='not-tracked'&&<small className="market-breakdown-note">{source??row.reason}</small>}
        </>;
        return row.state==='not-tracked'
          ?<div role="listitem" key={row.symbol} className={`market-breakdown-row missing ${row.state}`} aria-label={describeSectorRow(row)}>{content}</div>
          :<div role="listitem" key={row.symbol}><button type="button" data-sector-row className={`market-breakdown-row ${row.state}${row.olderSession?' older':''}`} aria-label={`${describeSectorRow(row)}. Open chart.`} title={row.state==='priced'?`${source}. Open ${row.symbol} chart`:`${row.reason}. Open ${row.symbol} chart`} onClick={()=>onCompany(row.symbol)}>{content}</button></div>;
      })}
    </div></>}
    {!shown.length&&<p className="market-breakdown-none" role="status">No sector funds match this filter.</p>}
    {summary.priced>0&&summary.strongest&&summary.weakest&&summary.strongest!==summary.weakest&&<p className="market-breakdown-foot">Widest gap between funds: {formatChange(summary.strongest.changePct)} {summary.strongest.symbol} versus {formatChange(summary.weakest.changePct)} {summary.weakest.symbol} ({summary.spread!.toFixed(2)} percentage points).</p>}
    {fiveDay&&summary.notTracked<rows.length&&<p className="market-breakdown-foot">5-session return comes from each tracked fund’s saved completed daily bars. Funds you do not track, or without a saved return, show an explicit row instead of a bar. It describes price moves, not their cause, and is not a recommendation.</p>}
    {!fiveDay&&<p className="market-breakdown-foot">Change is measured from each fund’s previous close using saved quotes, or the latest daily close when no quote is saved. Funds from an earlier session{summary.olderSession?` (${summary.olderSession} now)`:''} are listed after current ones and marked. It describes price moves, not their cause, and is not a recommendation.{summary.noPrice+summary.notTracked>0&&summary.notTracked<rows.length?` ${summary.noPrice+summary.notTracked} fund${summary.noPrice+summary.notTracked===1?' has':'s have'} no price data and ${summary.noPrice+summary.notTracked===1?'shows':'show'} an explicit row instead of a bar.`:''}</p>}
  </>;
  return collapsible
    ?<details className="panel market-breakdown" open={prefs.open} onToggle={event=>{if(event.currentTarget.open!==prefs.open)update({open:event.currentTarget.open});}}><summary>Market breakdown · sector funds</summary>{body}</details>
    :<section className="panel market-breakdown" aria-label="Market breakdown by sector fund">{body}</section>;
}
