import type {Instrument} from './types';
import {marketPriceFeedInfo} from './marketPriceFeed';
import './top-of-book.css';

type Quote = NonNullable<Instrument['market_quote']>;
const priceFormat = new Intl.NumberFormat(undefined,{style:'currency',currency:'USD',minimumFractionDigits:2,maximumFractionDigits:4});
const sizeFormat = new Intl.NumberFormat(undefined,{maximumFractionDigits:2});

export default function TopOfBook({quote,compact=false,showUnavailable=false}:{quote?:Quote|null;compact?:boolean;showUnavailable?:boolean}){
  if(!quote)return showUnavailable?<p className="top-of-book-unavailable">Best bid and ask are unavailable from this price source.</p>:null;
  const bid=typeof quote.bid==='number'&&Number.isFinite(quote.bid)&&quote.bid>0?quote.bid:null;
  const ask=typeof quote.ask==='number'&&Number.isFinite(quote.ask)&&quote.ask>0?quote.ask:null;
  const quoteMs=Date.parse(quote.quote_timestamp||'');
  if(!Number.isFinite(quoteMs)||(!bid&&!ask))return showUnavailable?<p className="top-of-book-unavailable">This source did not return a timestamped bid/ask quote.</p>:null;
  const twoSided=bid!=null&&ask!=null&&ask>=bid;
  const spread=twoSided?ask-bid:null;
  const mid=twoSided?(ask+bid)/2:null;
  const spreadPct=spread!=null&&mid!=null&&mid>0?spread/mid*100:null;
  const age=Date.now()-quoteMs;
  const freshness=marketPriceFeedInfo(quote.feed).freshnessMinutes*60_000;
  const stale=age < -3_000 || age > freshness;
  const timeLabel=new Intl.DateTimeFormat(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit'}).format(quoteMs);
  const size=(value:number|null|undefined)=>typeof value==='number'&&Number.isFinite(value)&&value>=0?`${sizeFormat.format(value)} shares`:'';
  return <div className={`top-of-book${compact?' top-of-book--compact':''}${stale?' top-of-book--stale':''}`} role="group" aria-label="Best bid and ask quote">
    <div className="top-of-book-sides">
      <div className="top-of-book-side"><span>Best bid</span><strong>{bid==null?'—':priceFormat.format(bid)}</strong>{size(quote.bid_size)&&<small>{size(quote.bid_size)}</small>}</div>
      <div className="top-of-book-side"><span>Best ask</span><strong>{ask==null?'—':priceFormat.format(ask)}</strong>{size(quote.ask_size)&&<small>{size(quote.ask_size)}</small>}</div>
    </div>
    <div className="top-of-book-summary">{twoSided&&spread!=null&&spreadPct!=null?<><strong>Spread {priceFormat.format(spread)}</strong><span>{spreadPct.toFixed(3)}% of midpoint</span></>:<span>No two-sided market; spread unavailable.</span>}</div>
    <small className="top-of-book-meta">{marketPriceFeedInfo(quote.feed).clockLabel} · quote {timeLabel}{stale?' · older quote':''}{quote.bid_exchange||quote.ask_exchange?` · venues ${quote.bid_exchange||'—'}/${quote.ask_exchange||'—'}`:''}</small>
    <small className="top-of-book-note">Top-of-book quote only; this is not full market depth.</small>
  </div>;
}
