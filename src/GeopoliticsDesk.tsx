import { useMemo, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { ExternalLink } from 'lucide-react';
import { groupSavedArticles, mergeStorySymbols, trackedStorySymbols } from './marketStoryUtils';
import type { EventItem, Instrument } from './types';
import { geopoliticsTopics as topics, policyDate } from './geopoliticsUtils';
import SavedArticleReader, { type ReaderJob } from './SavedArticleReader';

type Evidence={id:string;title:string;text:string;url:string;source:string;published_at:string;symbol:string;source_date_precision?:'day'|'instant'|null};

function GeopoliticsDesk({news,evidence,instruments,timezone,jobs,aiReady,onRefresh}:{
  news:EventItem[];evidence:Evidence[];instruments:Instrument[];timezone:string;jobs:ReaderJob[];aiReady:boolean;onRefresh:()=>void;
}) {
  const [topic,setTopic]=useState('');
  const [symbol,setSymbol]=useState('');
  const [days,setDays]=useState(7);
  const companies=instruments.filter(item=>item.verified&&item.status==='watching');
  const {rows,total}=useMemo(()=>{
    const tracked=new Set(instruments.filter(item=>item.verified&&item.status==='watching').map(item=>item.symbol));
    const now=Date.now();
    const rows=[...news.map(item=>({...item,origin:'company' as const,readerEligible:!item.occurs_at&&['news','company'].includes(item.kind),text:item.summary||'',symbol:mergeStorySymbols(item.symbol,...(item.mentioned_tickers||[]).map(match=>match.symbol))})),...evidence.map(item=>({...item,origin:'market' as const,readerEligible:true}))]
      .filter(item=>{const stamp=Date.parse(item.published_at);return stamp<=now&&stamp>=now-days*86400000;})
      .map(item=>({...item,symbol:trackedStorySymbols(item.symbol,tracked).join(', '),tags:topics.filter(group=>group.pattern.test(item.title+' '+item.text)).map(group=>group.label)}))
      .filter(item=>item.tags.length&&(!topic||item.tags.includes(topic)))
      .sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at));
    const all=groupSavedArticles(rows).filter(item=>!symbol||item.linkedSymbols.split(', ').includes(symbol));
    return {rows:all.slice(0,40),total:all.length};
  },[news,evidence,instruments,topic,symbol,days]);
  return <section className="panel research-pad">
    <div className="panel-heading"><div><h2>Geopolitics & policy</h2><p>Follow trade policy, regulation, and conflicts in saved company and market coverage. Tickers show recorded links and mentions.</p></div></div>
    <div className="form-grid"><label className="field-label">Topic<select value={topic} onChange={event=>setTopic(event.target.value)}><option value="">All topics</option>{topics.map(item=><option key={item.label}>{item.label}</option>)}</select></label>
    <label className="field-label">Company<select value={symbol} onChange={event=>setSymbol(event.target.value)}><option value="">All coverage</option>{companies.map(item=><option key={item.symbol} value={item.symbol}>{item.symbol} · {item.name}</option>)}</select></label>
    <label className="field-label">Published<select value={days} onChange={event=>setDays(Number(event.target.value))}><option value="7">Last 7 days</option><option value="30">Last 30 days</option></select></label></div>
    {rows.map(item=><article className="recent-evidence-card" key={item.id+item.url}>
      <div className="research-inline"><small>{item.tags.join(' · ')} · {item.source} · {policyDate(item.published_at,item.source_date_precision,timezone)}</small></div>
      <h3>{item.title}</h3>{item.text&&<p>{item.text.slice(0,360)}{item.text.length>360?'…':''}</p>}
      <div className="research-inline">{item.linkedSymbols.split(', ').filter(Boolean).map(ticker=><a className="research-badge" key={ticker} href={`/?view=news&symbol=${encodeURIComponent(ticker)}`}>{ticker}</a>)}
        {/^https?:\/\//i.test(item.url)&&<a href={item.url} target="_blank" rel="noreferrer">Original source <ExternalLink size={13}/></a>}</div>
      {item.readerEligible&&<SavedArticleReader id={item.id} origin={item.origin} source={item.source} excerpt={item.text} title={item.title} url={item.url} jobs={jobs} aiReady={aiReady} onRefresh={onRefresh}/>}
      {item.alternate_records.some(record=>record.readerEligible)&&<details><summary>Other saved copies · {item.alternate_records.filter(record=>record.readerEligible).length}</summary><p>Each record can have its own saved page and review.</p>{item.alternate_records.filter(record=>record.readerEligible).map(record=><div key={record.origin+':'+record.id}><strong>{record.source||'Saved source'}</strong><SavedArticleReader id={record.id} origin={record.origin} source={record.source} excerpt={record.text} title={record.title} url={record.url} jobs={jobs} aiReady={aiReady} onRefresh={onRefresh}/></div>)}</details>}
    </article>)}
    {total>rows.length&&<p>Showing the newest {rows.length} of {total} matching stories. Narrow the topic, company or dates to see the rest.</p>}
    {!rows.length&&<p>{news.length+evidence.length?'No saved stories match these filters.':'No saved stories yet.'}</p>}
  </section>;
}
export default withPanelBoundary(GeopoliticsDesk, 'Geopolitics');
