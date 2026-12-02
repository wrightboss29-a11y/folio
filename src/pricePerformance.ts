export type PricePoint = {date:string;close:number};
export type PerformanceReturn = {label:string;value:number;from:string;to:string};

/** Use complete saved-session windows; YTD starts at a recent previous-year close. */
export function pricePerformance(points:PricePoint[]):PerformanceReturn[] {
  const bars=points.filter(p=>Number.isFinite(p.close)&&p.close>0&&/^\d{4}-\d{2}-\d{2}$/.test(p.date)).slice().sort((a,b)=>a.date.localeCompare(b.date));
  const latest=bars.at(-1);
  if(!latest)return [];
  const returns:PerformanceReturn[]=[];
  for(const [label,sessions] of [['5 sessions',5],['21 sessions',21],['63 sessions',63]] as const){
    if(bars.length<=sessions)continue;
    const base=bars[bars.length-1-sessions];
    returns.push({label,value:(latest.close/base.close-1)*100,from:base.date,to:latest.date});
  }
  const year=Number(latest.date.slice(0,4));
  const yearStart=Date.parse(`${year}-01-01T00:00:00Z`);
  const base=bars.filter(bar=>bar.date.slice(0,4)===String(year-1)).at(-1);
  if(base&&yearStart-Date.parse(`${base.date}T00:00:00Z`)<=7*86400000){
    returns.push({label:'YTD',value:(latest.close/base.close-1)*100,from:base.date,to:latest.date});
  }
  return returns;
}
