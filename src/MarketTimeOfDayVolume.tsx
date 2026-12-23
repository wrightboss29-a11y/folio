import { useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { request } from './api';
import { marketPriceFeedInfo, type MarketPriceFeed } from './marketPriceFeed';
import './market-screen.css';
import './market-screen-compact.css';

type VolumeBucket={start:string;end:string;ratio:number|null;symbols:number;baseline_sessions:number};
type VolumeProfile={feed:MarketPriceFeed;session:string|null;as_of:string|null;is_live:boolean;symbols_total:number;symbols_current:number;symbols_with_baseline:number;lookback_sessions:number;bucket_minutes:number;buckets:VolumeBucket[];note:string};

function easternTime(value:string|null){
 if(!value)return 'time unavailable';
 const date=new Date(value);
 return Number.isFinite(date.getTime())?date.toLocaleTimeString('en-US',{timeZone:'America/New_York',hour:'numeric',minute:'2-digit'}):'time unavailable';
}

function VolumeLine({buckets}:{buckets:VolumeBucket[]}){
 const width=820,height=170,left=54,right=18,top=14,bottom=38,plotWidth=width-left-right,plotHeight=height-top-bottom;
 const values=buckets.flatMap(item=>item.ratio==null?[]:[item.ratio]);
 const maxY=Math.max(2,Math.min(8,Math.ceil(Math.max(...values,1.2))));
 const x=(index:number)=>left+(buckets.length<=1?0:index*plotWidth/(buckets.length-1));
 const y=(value:number)=>top+(maxY-Math.min(maxY,Math.max(0,value)))*plotHeight/maxY;
 let path='',connected=false;
 const points=buckets.map((bucket,index)=>{
   if(bucket.ratio==null){connected=false;return null;}
   const point=`${x(index)},${y(bucket.ratio)}`;
   path+=`${connected?'L':'M'}${point} `;connected=true;
   return {bucket,index,value:bucket.ratio};
 });
 const ticks=Array.from(new Set([0,1,maxY])).sort((a,b)=>a-b);
 return <div className="market-volume-chart-wrap"><svg className="market-volume-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Median tracked-stock volume ratio by fifteen-minute market session interval">
  <title>Intraday volume versus same-time baseline</title><desc>Each point compares a stock's volume in this fifteen-minute period with its own average for the same period across up to five previous sessions. The chart shows the median across matched tickers.</desc>
  {ticks.map(tick=><g key={tick}><line x1={left} x2={width-right} y1={y(tick)} y2={y(tick)} className={tick===1?'market-volume-baseline':'market-volume-grid'}/><text x={left-9} y={y(tick)+4} textAnchor="end" className="market-volume-axis">{tick}×</text></g>)}
  <path d={path.trim()} className="market-volume-line"/>
  {points.map(point=>point&&<g key={point.index}><circle cx={x(point.index)} cy={y(point.value)} r="3.4" className="market-volume-point"><title>{point.bucket.start}–{point.bucket.end}: {point.value.toFixed(2)}× same-time baseline across {point.bucket.symbols} tickers; median of {point.bucket.baseline_sessions} historical sessions per ticker.</title></circle></g>)}
  {buckets.map((bucket,index)=>index%4===0&&<text key={bucket.start} x={x(index)} y={height-10} textAnchor="middle" className="market-volume-axis">{bucket.start}</text>)}
 </svg></div>;
}

export default function MarketTimeOfDayVolume(){
 const [profile,setProfile]=useState<VolumeProfile|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState(''),[revision,setRevision]=useState(0);
 useEffect(()=>{
  let active=true,busy=false;
  const load=async()=>{
   if(busy)return;busy=true;setLoading(true);setError('');
   try{
    const result=await request<VolumeProfile>('/api/market-screen/volume-profile');
    if(!Array.isArray(result.buckets)||!Number.isFinite(result.symbols_total))throw new Error('The monitor returned an invalid volume profile.');
    if(active)setProfile(result);
   }catch(reason){if(active)setError(reason instanceof Error?reason.message:'Time-of-day volume is unavailable.');}
   finally{busy=false;if(active)setLoading(false);}
  };
  void load();
  const timer=globalThis.setInterval(()=>{if(!document.hidden)void load();},300000);
  const visible=()=>{if(!document.hidden)void load();};
  document.addEventListener('visibilitychange',visible);
  return()=>{active=false;globalThis.clearInterval(timer);document.removeEventListener('visibilitychange',visible);};
 },[revision]);
 const ratios=profile?.buckets.filter(bucket=>bucket.ratio!=null)||[];
 const feedInfo=profile?marketPriceFeedInfo(profile.feed):null;
 return <section className={`market-screen-volume${profile&&!loading&&!ratios.length?' is-empty':''}`} aria-label="Time-of-day volume profile">
  <header><div><h2>Time-of-day volume</h2><p>For each ticker, compare this 15-minute period with its own recent volume at the same time. The line is the median across matched tickers.</p></div><button type="button" onClick={()=>setRevision(value=>value+1)} disabled={loading}><RefreshCw size={14} className={loading?'spin':''}/>{loading?'Updating…':'Refresh profile'}</button></header>
  <div className="market-volume-meta" aria-live="polite"><span>{profile?.session?(profile.is_live?'Current session':'Latest saved session')+' · '+profile.session:'Loading saved sessions…'}</span><span>{feedInfo?.clockLabel||'Selected price feed'}{profile?.as_of?` · as of ${easternTime(profile.as_of)} ET`:''}</span><span>{profile?`${profile.symbols_with_baseline} of ${profile.symbols_total} tickers with a matched baseline · ${profile.lookback_sessions} prior sessions available`:'Matching saved bars required'}</span></div>
  {error&&<p className="market-volume-error" role="status">{error}{profile?' · showing the last saved profile':''}</p>}
  {profile&&ratios.length>0?<VolumeLine buckets={profile.buckets}/>:!loading&&<p className="market-volume-empty">No complete 15-minute intervals have enough history yet. Folio needs at least three of the prior five saved sessions for each ticker shown.</p>}
  <div className="market-volume-legend"><span><i/>Current session median</span><span><i className="baseline"/>Same-time historical average (1.0×)</span></div>
  <small className="market-volume-note">{profile?.note||'Uses saved one-minute bars from the selected provider; it does not fetch new data. Missing or stale ticker intervals are omitted. Volume shows activity, not price direction, sentiment, or market-wide trading.'}</small>
 </section>;
}
