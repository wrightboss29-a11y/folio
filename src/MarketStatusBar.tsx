import { useEffect, useState } from 'react';
import { startVisibleInterval } from './visibleInterval';
import { compactAge, formatCountdown, sessionCountdown } from './marketStatus';
import type { MarketStatus } from './marketStatus';
import { marketPriceFeedInfo } from './marketPriceFeed';
import { formatShortDateTime } from './marketTime';
import type { MarketPriceFeed } from './marketPriceFeed';
import './market-screen-ui.css';

/**
 * One place for data freshness: price state, feed, newest price, and when the monitor last answered.
 * The state comes from saved quotes only; it never claims the exchange is open or closed.
 */
export default function MarketStatusBar({status,feed,timeZone,monitorAt,connectionLost,onConnect}:{status:MarketStatus;feed:MarketPriceFeed;timeZone:string;monitorAt:number;connectionLost:boolean;onConnect:()=>void}) {
  const [now,setNow]=useState(Date.now);
  useEffect(()=>{setNow(Date.now());return startVisibleInterval(()=>setNow(Date.now()),15000);},[]);
  const clock=(ms:number)=>formatShortDateTime(new Date(ms).toISOString(),timeZone);
  const countdown=sessionCountdown(now);
  const hours=countdown.state;
  const monitorAge=compactAge(monitorAt,now);
  const state=connectionLost?'lost':status.kind;
  const badge=connectionLost?'Connection interrupted':status.kind==='live'?(status.fresh<status.total?'Some prices current':'Prices current'):status.kind==='stale'?'No recent prices':'No saved quotes';
  const latestAge=compactAge(status.latestAt,now);
  const note=status.kind==='none'?'Connect a price feed to see quotes. Nothing is estimated in the meantime.'
    :status.kind==='stale'?(hours==='regular'?'It is inside regular hours, so check the price feed.':'Outside regular hours prices normally stop updating.')
    :status.otherFeed?`${status.otherFeed} saved quote${status.otherFeed===1?' is':'s are'} from another feed and shown as older.`:'';
  return <section className="ms-status" data-state={state} aria-label="Data status">
    <strong className="ms-status-badge"><i aria-hidden="true"/>{badge}</strong>
    <span>{marketPriceFeedInfo(feed).clockLabel}</span>
    {status.latestAt!=null&&<span>Latest price {clock(status.latestAt)}{latestAge?` (${latestAge} ago)`:''}</span>}
    {status.total>0&&<span>{status.fresh} of {status.total} quotes current</span>}
    <span title="Weekdays 9:30 AM to 4:00 PM New York time. Exchange holidays and early closes are not checked, so the countdown can be wrong on those days.">{hours==='regular'?`Regular U.S. hours · closes in ${formatCountdown(countdown.minutes)}`:`Outside regular U.S. hours · regular session in ${formatCountdown(countdown.minutes)}`} (holidays unchecked)</span>
    <span className="ms-status-monitor">{connectionLost?`Showing data from ${clock(monitorAt)}`:`Monitor answered ${!monitorAge||monitorAge==='under a minute'?'just now':`${monitorAge} ago`}`}</span>
    {note&&<span className="ms-status-note">{note}</span>}
    {status.kind!=='live'&&!connectionLost&&<button type="button" className="text-button" onClick={onConnect}>Check price data</button>}
  </section>;
}
