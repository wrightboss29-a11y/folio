import type { Bar, MarketBenchmarkQuote } from './types';
import { quoteSessionKey } from './marketBreadth';
import SessionSparkline from './SessionSparkline';
import { useSessionBars } from './useSessionCharts';
import { isFreshQuote } from './marketBreadth';
import { marketPriceFeedInfo } from './marketPriceFeed';
import type { MarketPriceFeed } from './marketPriceFeed';
import './market-benchmark-context.css';

export default function MarketBenchmarkStrip({quotes,timezone,onConnect,charts,sampled,selectedFeed,quietSource=false}:{quotes:MarketBenchmarkQuote[];timezone:string;onConnect:()=>void;charts?:Record<string,Bar[]>;sampled?:Record<string,boolean>;selectedFeed?:MarketPriceFeed;/** Show a quote's source and time only when it is not current; the screen-wide status line covers the rest. */quietSource?:boolean}){
  const now=Date.now();
  const expectedFeed=selectedFeed||quotes.find(quote=>quote.feed)?.feed||'iex';
  // Without a parent-supplied `charts`, load the saved intraday bars through the shared cache.
  const own=useSessionBars(quotes.map(quote=>quote.symbol),{feed:quotes.some(quote=>quote.feed)?expectedFeed:undefined,enabled:!charts});
  const fresh=quotes.filter(quote=>quote.feed===expectedFeed&&isFreshQuote(quote,timezone,now));
  return <section className="panel market-benchmark-panel" aria-label="Market benchmark context">
    <div className="market-benchmark-heading"><div><div className="eyebrow">MARKET BACKDROP</div><h4>Reference moves</h4><p>Selected-feed change from each fund’s previous close.</p></div><small>{fresh.length}/{quotes.length} recent</small></div>
    <div className="market-benchmark-grid">{quotes.map(quote=>{
      const current=quote.feed===expectedFeed&&isFreshQuote(quote,timezone,now);
      const change=quote.change_pct;
      const time=quote.timestamp?new Date(quote.timestamp).toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit',timeZone:timezone}):null;
      return <article key={quote.symbol} className="market-benchmark-card"><div><strong>{quote.symbol}</strong><small>{quote.name}</small></div><b className={change==null?'':change>0?'positive':change<0?'negative':''}>{change==null?'—':`${change>0?'+':''}${change.toFixed(2)}%`}</b><SessionSparkline symbol={quote.symbol} bars={charts?charts[quote.symbol]||[]:own.barsFor(quote.symbol)} status={charts?'ready':own.statusFor(quote.symbol)} session={quoteSessionKey(quote.timestamp||'')||undefined} sampled={sampled?.[quote.symbol]===true}/><small>{quote.close==null?'No saved trade':`$${quote.close.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})}`}</small>{!(quietSource&&current)&&<small>{quote.timestamp&&quote.feed?`${marketPriceFeedInfo(quote.feed).shortName} · ${time}${current?'':' · old'}`:'Waiting for price data'}</small>}</article>;
    })}</div>
    <p className="market-benchmark-note">SPY, QQQ and SMH are market references, not added holdings. Quote times can differ; these changes provide context and do not show what caused a stock move.</p>
    {!fresh.length&&<button type="button" className="text-button" onClick={onConnect}>Connect or check price data</button>}
  </section>;
}
