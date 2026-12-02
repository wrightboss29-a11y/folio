export type NewsBriefItem={
 title?:string;
 text?:string|null;
 url?:string;
 source?:string;
 published_at?:string;
 symbol?:string;
};

type BriefInput={items:NewsBriefItem[];totalCount:number;filters:string[];asOf?:Date};

function clean(value:string|undefined|null,limit:number){
 const text=(value||'').replace(/[\u0000-\u001f\u007f]+/g,' ').replace(/\s+/g,' ').trim();
 return text.length>limit?`${text.slice(0,limit-1).trimEnd()}…`:text;
}

function safeLink(value:string|undefined){
 try{const parsed=new URL(value||'');return parsed.protocol==='https:'&&!parsed.username&&!parsed.password?value:'';}
 catch{return '';}
}

/** Plain-text handoff of the saved source records currently shown in Folio. */
export function buildNewsBrief({items,totalCount,filters,asOf=new Date()}:BriefInput){
 const matching=Math.max(items.length,totalCount);
 const lines=[
  'FOLIO · SAVED NEWS & EVIDENCE',
  `Snapshot: ${asOf.toISOString()}`,
  `Filters: ${clean(filters.join(' · '),500)||'none'}`,
  `Included: ${items.length} displayed of ${matching} matching saved source items.`,
 ];
 if(items.length<matching)lines.push('Partial view: load more matching items before copying if you need the remaining records.');
 lines.push('');
 items.forEach((item,index)=>{
  const symbol=clean(item.symbol,24),parsedDate=item.published_at?new Date(item.published_at):null;
  const sourceDate=parsedDate&&Number.isFinite(parsedDate.valueOf())?parsedDate.toISOString():'date unavailable';
  const title=clean(item.title,300)||'Untitled headline';
  lines.push(`${index+1}. ${symbol?`[${symbol}] `:''}${title}`);
  lines.push(`Source timestamp: ${sourceDate} (as saved; source date semantics may vary).`);
  lines.push(`Publisher: ${clean(item.source,160)||'Unavailable'}`);
  const excerpt=clean(item.text,500);
  if(excerpt&&excerpt!==title)lines.push(`Saved excerpt: ${excerpt}`);
  lines.push(`Original source: ${safeLink(item.url)||'link unavailable'}`,'');
 });
 lines.push('Coverage note: This includes saved headlines and excerpts only, not full articles or AI analysis. Feeds may be delayed or incomplete. Ticker/theme matches and timing do not establish a business relationship, cause, or price impact.');
 return lines.join('\n');
}
