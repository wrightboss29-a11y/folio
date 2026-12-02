import { Link2 } from 'lucide-react';
import type { EventItem } from './types';
import './shared-story-links.css';

export function SharedStoryLinks({event,onSelect}:{event:EventItem;onSelect:(symbol:string)=>void}){
 const links=event.shared_tickers||[];const total=event.shared_ticker_count||links.length;
 if(total<1)return null;
 return <details className="shared-story-links">
  <summary><Link2 size={14}/> Same article link under {total} other tracked {total===1?'ticker':'tickers'}</summary>
  <p>Folio recognizes the same source URL after removing known tracking parameters and a www alias. This shared saved link does not establish a company relationship, independent reporting, or stock-price effect.</p>
  <div className="shared-story-tickers">{links.map(item=><button type="button" key={item.symbol} onClick={()=>onSelect(item.symbol)}><strong>{item.symbol}</strong><span>{item.relationship==='underlying'?`Underlying: ${item.matched_symbol}`:item.name}</span></button>)}</div>
  {total>links.length&&<small>{total-links.length} more tickers share this link.</small>}
 </details>;
}
