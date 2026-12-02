import { useEffect, useState } from 'react';
import { ExternalLink, FileText, Search, Sparkles } from 'lucide-react';
import { request } from './api';
import type { Instrument } from './types';

const issuerArchives: Record<string, string> = {
  NVDA: 'https://investor.nvidia.com/financial-info/quarterly-results/default.aspx',
  META: 'https://investor.atmeta.com/investor-events/',
  BE: 'https://investor.bloomenergy.com/financials-and-filings/quarterly-results/default.aspx',
};

type Transcript = { id:string; title:string; symbol:string; url:string };
type Review = { id:string; document_id:string; label:string; status:string; error?:string; result?:{
  summary?:string; scope_note?:string; facts?:{quote:string}[]; uncertainties?:string[];
} };

export default function EarningsTranscripts({instruments,documents,enabled,busy,action,initialSymbol}:{
  instruments:Instrument[]; documents:Transcript[]; enabled:boolean; busy:boolean;
  initialSymbol?:string;
  action:(path:string,payload:unknown,message?:string)=>Promise<unknown>;
}) {
  const companies = instruments.filter(item=>item.verified&&item.status==='watching');
  const [symbol,setSymbol]=useState(()=>companies.find(item=>item.symbol===initialSymbol)?.symbol
    ||companies.find(item=>item.symbol==='NVDA')?.symbol||companies[0]?.symbol||'');
  const [title,setTitle]=useState('');
  const [source,setSource]=useState('');
  const [text,setText]=useState('');
  const [file,setFile]=useState<File|null>(null);
  const [error,setError]=useState('');
  const [saving,setSaving]=useState(false);
  const [reviews,setReviews]=useState<Review[]>([]);
  const [selectedId,setSelectedId]=useState('');
  const [searching,setSearching]=useState(false);
  const [leads,setLeads]=useState<{title:string;url:string;site:string}[]>([]);
  const [searchStatus,setSearchStatus]=useState('');
  const company=companies.find(item=>item.symbol===symbol);
  const calls=documents.filter(item=>item.symbol===symbol&&item.title.startsWith('Earnings call · '));
  const selected=calls.find(item=>item.id===selectedId)||calls[0];

  async function searchTranscripts() {
    setSearching(true);setSearchStatus('');setLeads([]);
    try {
      const params=new URLSearchParams({q:[company?.name,symbol,title.trim(),'earnings call transcript'].filter(Boolean).join(' ').slice(0,150)});
      const result=await request<{available:boolean;message:string;items:typeof leads}>('/api/research/web-search?'+params);
      const matches=result.items.filter(item=>/transcript/i.test(item.title)&&/^https?:\/\//i.test(item.url)).slice(0,6);
      setLeads(matches);
      setSearchStatus(!result.available?result.message:matches.length?'Check the reporting period and the source before importing.':'No transcript leads found. Try entering the fiscal quarter.');
    } catch(reason) {setSearchStatus((reason as Error).message);}
    finally {setSearching(false);}
  }

  useEffect(()=>{
    if(!selected) return;
    let active=true;
    const refresh=()=>void request<{jobs:Review[]}>('/api/research/document-jobs').then(
      result=>{if(active)setReviews(result.jobs.filter(job=>job.document_id===selected.id));},
      ()=>{if(active)setError('Saved transcript reviews could not be loaded.');});
    refresh();
    const interval=window.setInterval(()=>{if(!document.hidden)refresh();},10000);
    return ()=>{active=false;window.clearInterval(interval);};
  },[selected?.id]);

  async function save(analyze:boolean) {
    setError('');setSaving(true);
    try {
      if(!company||!title.trim()||(!file&&!text.trim()))throw Error('Choose a company, enter the reporting period, and supply the transcript.');
      const input={title:'Earnings call · '+title.trim(),symbol,url:source};
      let id:unknown;
      if(file){
        if(file.size>5000000)throw Error('Choose a PDF under 5 MB.');
        const bytes=new Uint8Array(await file.arrayBuffer());
        let binary='';
        for(const byte of bytes)binary+=String.fromCharCode(byte);
        id=await action('document/pdf',{...input,content:btoa(binary)},'Earnings call transcript saved.');
      }else id=await action('document',{...input,text},'Earnings call transcript saved.');
      if(typeof id!=='string')return;
      setSelectedId(id);
      setTitle('');setSource('');setFile(null);setText('');
      if(analyze)await action('document/analyze',{id},'Transcript sections queued for local AI.');
    }catch(reason){setError((reason as Error).message);}
    finally{setSaving(false);}
  }

  return <section className="panel research-pad"><details>
    <summary><strong><FileText size={15}/> Earnings call transcripts</strong></summary>
    <p>Find a transcript in the company’s investor materials. Save a text PDF or paste the transcript to review guidance, operating results, and risks with local AI.</p>
    <label className="field-label">Company<select value={symbol} disabled={searching||saving} onChange={event=>{setSymbol(event.target.value);setTitle('');setSource('');setFile(null);setText('');setSelectedId('');setReviews([]);setLeads([]);setSearchStatus('');setError('');}}>
      {companies.map(item=><option key={item.symbol} value={item.symbol}>{item.symbol} · {item.name}</option>)}
    </select></label>
    <div className="research-inline">
      {issuerArchives[symbol]&&<a href={issuerArchives[symbol]} target="_blank" rel="noreferrer">Investor materials <ExternalLink size={13}/></a>}
      {symbol==='NVDA'&&<a href="https://s201.q4cdn.com/141608511/files/content_files/NVDA-3Q27-Earnings-Transcript.pdf" target="_blank" rel="noreferrer">Q3 FY2027 transcript <ExternalLink size={13}/></a>}
      {company&&<a href={`/?view=news&symbol=${encodeURIComponent(symbol)}`}>Find more company coverage <ExternalLink size={13}/></a>}
      <button type="button" className="button secondary" disabled={!company||searching} onClick={()=>void searchTranscripts()}><Search size={14}/>{searching?'Searching…':'Find transcripts'}</button>
    </div>
    {searchStatus&&<p role="status">{searchStatus}</p>}
    {!!leads.length&&<ul>{leads.map(lead=><li key={lead.url}><a href={lead.url} target="_blank" rel="noreferrer">{lead.title} <ExternalLink size={13}/></a> <small>{lead.site}</small> <button type="button" className="text-button" onClick={()=>setSource(lead.url)}>Use source link</button></li>)}</ul>}
    <form onSubmit={event=>{event.preventDefault();void save(false);}}>
      <div className="form-grid"><label className="field-label">Reporting period<input required value={title} onChange={event=>setTitle(event.target.value)} maxLength={240} placeholder="Q3 FY2027"/></label>
      <label className="field-label">Original source URL<input type="url" value={source} onChange={event=>setSource(event.target.value)} placeholder="https://…"/></label></div>
      <label className="field-label">Transcript PDF<input key={file?file.name:'empty'} type="file" accept=".pdf,application/pdf" onChange={event=>setFile(event.target.files?.[0]||null)}/>{file&&<small>{file.name} · <button type="button" className="text-button" onClick={()=>setFile(null)}>Remove</button></small>}</label>
      {!file&&<label className="field-label">Transcript text<textarea rows={5} value={text} onChange={event=>setText(event.target.value)} maxLength={120000}/></label>}
      <div className="research-inline"><button type="submit" className="button secondary" disabled={busy||saving}>Save transcript</button>
      <button type="submit" className="button primary" disabled={busy||saving||!enabled} onClick={event=>{const form=event.currentTarget.form;if(form?.reportValidity()){event.preventDefault();void save(true);}}}><Sparkles size={14}/>Save and analyze</button></div>
    </form>
    {selected&&<section className="research-pad"><h3>Saved calls</h3><label className="field-label">Transcript<select value={selected.id} onChange={event=>{setSelectedId(event.target.value);setReviews([]);}}>{calls.map(call=><option key={call.id} value={call.id}>{call.title}</option>)}</select></label>
      <div className="research-inline"><button className="button secondary" disabled={busy||!enabled} onClick={()=>void action('document/analyze',{id:selected.id},'Transcript sections queued for local AI.')}>Analyze sections</button>
      {selected.url&&<a href={selected.url} target="_blank" rel="noreferrer">Original transcript <ExternalLink size={13}/></a>}</div>
      {reviews.filter(job=>job.document_id===selected.id).map(job=><details key={job.id}><summary>{job.label} · {job.status}</summary>
        {job.error&&<p>Analysis failed. Select Analyze sections to retry.</p>}
        {job.result&&<><p>{job.result.summary}</p>{job.result.facts?.map((fact,index)=><blockquote key={index}>{fact.quote}</blockquote>)}
          {job.result.uncertainties?.map((point,index)=><p key={index}>{point}</p>)}<small>{job.result.scope_note}</small></>}
      </details>)}
    </section>}
    {error&&<p role="alert">{error}</p>}
  </details></section>;
}
