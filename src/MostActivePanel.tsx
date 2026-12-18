import { useMemo } from 'react';
import { QuotePreviewTarget } from './CompanyQuotePreview';
import SessionSparkline from './SessionSparkline';
import TileRow from './TileRow';
import { quoteSessionKey } from './marketBreadth';
import { marketPriceFeedInfo, type MarketPriceFeed } from './marketPriceFeed';
import { formatVolume, rankMostActive } from './mostActive';
import { useSessionBars } from './useSessionCharts';
import type { Instrument } from './types';
import './market-breakdown.css';

/** Tracked companies ranked by saved share volume for the newest session. */
export default function MostActivePanel({instruments,timeZone,feed,limit,onOpen,refreshToken}:{instruments:Instrument[];timeZone:string;feed:MarketPriceFeed;limit:number;onOpen:(symbol:string)=>void;refreshToken?:number}) {
  const result=useMemo(()=>rankMostActive(instruments,timeZone,Date.now(),limit,feed),[instruments,timeZone,limit,feed]);
  const charts=useSessionBars(result.rows.map(row=>row.symbol),{feed,refreshToken});
  const bySymbol=new Map(instruments.map(item=>[item.symbol,item]));
  const info=marketPriceFeedInfo(feed);
  const time=(stamp:string)=>new Date(stamp).toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit',timeZone});
  return <section className="market-screen-prices most-active-panel"><header><h2>Most active</h2><small>{result.session||'No session data'} · {result.rows.length} shown</small></header>
    <TileRow>{result.rows.map(row=>{
      const item=bySymbol.get(row.symbol);
      if(!item)return null;
      const older=row.basis==='snapshot'&&!row.fresh;
      return <QuotePreviewTarget key={row.symbol} instrument={item} className={row.changePct==null?'':row.changePct>=0?'up':'down'}
        title={`${row.name} · ${row.volume.toLocaleString('en-US')} shares saved for ${row.session}`} onOpen={onOpen}>
        <strong>{row.symbol}</strong>
        <SessionSparkline symbol={row.symbol} bars={charts.barsFor(row.symbol)} status={charts.statusFor(row.symbol)} session={quoteSessionKey(row.asOf,timeZone)}/>
        <span>{formatVolume(row.volume)} shares</span>
        <b>{row.changePct==null?'—':`${row.changePct>0?'+':''}${row.changePct.toFixed(2)}%`}</b>
        <small>{row.basis==='snapshot'?`${marketPriceFeedInfo(row.feed).clockLabel} · ${time(row.asOf)}${older?' · older snapshot':''}`:`Daily close · ${row.asOf}`}</small>
      </QuotePreviewTarget>;
    })}</TileRow>
    {!result.rows.length&&<p>{result.eligible?'No saved share volume for the newest session yet. Volume appears with saved price snapshots or daily closes; nothing is estimated.':'No confirmed companies to rank yet.'}</p>}
    <small className="most-active-note">Ranked by saved share volume, not by dollars traded. {feed==='iex'?`${info.shortName} volume covers one exchange, so it understates the whole market. `:''}{result.earlierSession>0?`${result.earlierSession} name${result.earlierSession===1?'':'s'} with volume only from an earlier session ${result.earlierSession===1?'is':'are'} left out. `:''}{result.withoutVolume>0?`${result.withoutVolume} of ${result.eligible} tracked names have no saved volume.`:''}</small>
  </section>;
}
