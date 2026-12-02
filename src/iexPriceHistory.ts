export type IEXTradeSample = { checked_at:string; traded_at:string; price:number };
export type IEXTradeHistory = {
  symbol:string; days:number; retention_days:number; sample_interval_seconds:number;
  checked_at:string|null; samples:IEXTradeSample[];
};
export type IEXTradePoint = IEXTradeSample & { tradeTime:number; checkTime:number };

/** A repeated stale trade is one observation, not another price move. */
export function uniqueIexTradeSeries(samples:IEXTradeSample[],days:number,now=Date.now()):IEXTradePoint[]{
  if(!Array.isArray(samples)||!Number.isInteger(days)||days<1||days>35||!Number.isFinite(now))return [];
  const cutoff=now-days*24*60*60*1000;
  const ordered=samples.flatMap(sample=>{
    const tradeTime=Date.parse(sample.traded_at),checkTime=Date.parse(sample.checked_at);
    if(!Number.isFinite(sample.price)||sample.price<=0||!Number.isFinite(tradeTime)||!Number.isFinite(checkTime)
      ||tradeTime<cutoff||tradeTime>now+60_000||checkTime>now+60_000)return [];
    return [{...sample,tradeTime,checkTime}];
  }).sort((a,b)=>a.tradeTime-b.tradeTime||a.checkTime-b.checkTime);
  const unique=new Map<number,IEXTradePoint>();
  for(const point of ordered)unique.set(point.tradeTime,point);
  return [...unique.values()];
}
export function sampledTradeChange(points:IEXTradePoint[]):number|null{
  if(points.length<2||points[0].price<=0)return null;
  return (points[points.length-1].price/points[0].price-1)*100;
}
