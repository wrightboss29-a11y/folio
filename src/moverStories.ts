type CompanyStory = {id:string;symbol:string;kind?:string;title:string;url:string;source:string;published_at:string;story_key?:string|null};
/** Nearby saved items are context, not proof of a catalyst. */
export function nearbyMoverStories<T extends CompanyStory>(stories:T[],symbol:string,day:string,timezone:string,asOf:number,limit=3,dailyClose=false):T[] {
  const end=Date.parse(`${day}T00:00:00Z`);
  if(!Number.isFinite(end)||new Date(end).toISOString().slice(0,10)!==day||!Number.isFinite(asOf))return [];
  // Monday moves can reflect Friday-after-close and weekend news. For other
  // dates retain the tighter previous-day window to avoid unrelated context.
  const lookbackDays=new Date(end).getUTCDay()===1?3:1;
  const previous=new Date(end-lookbackDays*86400000).toISOString().slice(0,10);
  const format=new Intl.DateTimeFormat('en-CA',{timeZone:timezone,year:'numeric',month:'2-digit',day:'2-digit'});
  const easternDate=new Intl.DateTimeFormat('en-CA',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'});
  const easternTime=new Intl.DateTimeFormat('en-GB',{timeZone:'America/New_York',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
  const seen=new Set<string>();
  return stories.filter(item=>{
    if(!item.symbol.split(',').map(value=>value.trim().toUpperCase()).includes(symbol.toUpperCase())||!item.kind||!['news','company','filing','earnings'].includes(item.kind)||!item.title.trim())return false;
    const timestamp=Date.parse(item.published_at);
    if(!Number.isFinite(timestamp)||timestamp>asOf)return false;
    if(dailyClose&&easternDate.format(new Date(timestamp))===day&&easternTime.format(new Date(timestamp))>'16:00:00')return false;
    const localDay=format.format(new Date(timestamp));
    if(localDay<previous||localDay>day)return false;
    try {if(new URL(item.url).protocol!=='https:')return false;}catch{return false;}
    return true;
  }).sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at)).filter(item=>{
    const key=item.story_key||item.url;
    if(seen.has(key))return false;
    seen.add(key);return true;
  }).slice(0,limit);
}

/** Broad sources are useful move context, but do not attribute them to a ticker. */
export function nearbyMarketStories<T extends CompanyStory>(stories:T[],day:string,timezone:string,asOf:number,limit=2,dailyClose=false):T[] {
  const end=Date.parse(`${day}T00:00:00Z`);
  if(!Number.isFinite(end)||new Date(end).toISOString().slice(0,10)!==day||!Number.isFinite(asOf))return [];
  const lookbackDays=new Date(end).getUTCDay()===1?3:1;
  const previous=new Date(end-lookbackDays*86400000).toISOString().slice(0,10);
  const localDate=new Intl.DateTimeFormat('en-CA',{timeZone:timezone,year:'numeric',month:'2-digit',day:'2-digit'});
  const easternDate=new Intl.DateTimeFormat('en-CA',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit'});
  const easternTime=new Intl.DateTimeFormat('en-GB',{timeZone:'America/New_York',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
  return stories.filter(item=>{
    if(item.symbol.trim()||!item.title.trim())return false;
    const timestamp=Date.parse(item.published_at);
    if(!Number.isFinite(timestamp)||timestamp>asOf)return false;
    if(dailyClose&&easternDate.format(new Date(timestamp))===day&&easternTime.format(new Date(timestamp))>'16:00:00')return false;
    const publishedDay=localDate.format(new Date(timestamp));
    if(publishedDay<previous||publishedDay>day)return false;
    try {if(new URL(item.url).protocol!=='https:')return false;}catch{return false;}
    return true;
  }).sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at)).filter((item,index,items)=>items.findIndex(other=>(other.story_key||other.url)===(item.story_key||item.url))===index).slice(0,limit);
}
