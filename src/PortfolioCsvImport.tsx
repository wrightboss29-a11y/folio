import {useState,type ChangeEvent} from 'react';
import {ArrowRight,Check,Download,FileSpreadsheet,LoaderCircle,Upload,XCircle} from 'lucide-react';
import {request} from './api';
import type {Instrument} from './types';
import './portfolioImport.css';

type PreviewRow={row:number;symbol:string;name:string;quantity:number|null;avg_cost:number|null;current_quantity:number|null;current_avg_cost:number|null;errors:string[]};
type Preview={preview_id:string|null;can_import:boolean;rows:PreviewRow[];errors:{row:number;symbol:string;message:string}[];accepted_count:number;message:string};
type ApiResult<T>={ok:boolean;result:T};

function number(value:number|null){return value==null?'—':new Intl.NumberFormat('en-US',{maximumFractionDigits:6}).format(value);}
function dollars(value:number|null){return value==null?'—':new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:4}).format(value);}

export default function PortfolioCsvImport({instruments,onComplete}:{instruments:Instrument[];onComplete:(count:number,unchanged:number)=>void}){
  const [preview,setPreview]=useState<Preview|null>(null),[fileName,setFileName]=useState(''),[loading,setLoading]=useState(false),[error,setError]=useState('');
  const confirmed=instruments.filter(item=>item.verified&&item.status==='watching').length;

  async function selectFile(event:ChangeEvent<HTMLInputElement>){
    const file=event.currentTarget.files?.[0];event.currentTarget.value='';if(!file)return;
    setPreview(null);setError('');setFileName(file.name);
    if(file.size>1_000_000){setError('Choose a CSV file up to 1 MB.');return;}
    setLoading(true);
    try{const csv_text=await file.text();const response=await request<ApiResult<Preview>>('/api/portfolio/import/preview',{csv_text});setPreview(response.result);}
    catch(reason){setError((reason as Error).message||'Could not preview this CSV file.');}
    finally{setLoading(false);}
  }

  async function commit(){
    if(!preview?.can_import||!preview.preview_id)return;
    setLoading(true);setError('');
    try{const response=await request<ApiResult<{count:number;unchanged_count:number}>>('/api/portfolio/import/commit',{preview_id:preview.preview_id});setLoading(false);onComplete(response.result.count,response.result.unchanged_count);return;}
    catch(reason){setError((reason as Error).message||'Could not import these positions. Preview the file again if a holding changed.');}
    finally{setLoading(false);}
  }

  function downloadTemplate(){
    const blob=new Blob(['symbol,quantity,avg_cost\r\n'],{type:'text/csv;charset=utf-8'});const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download='folio-positions-template.csv';link.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  }

  return <div className="portfolio-import">
    <p className="portfolio-import-intro">Import manual share counts and average costs from a CSV. Folio previews every row first; nothing changes until you confirm.</p>
    <div className="portfolio-import-actions"><label className="button primary"><Upload size={15}/>{fileName?'Choose another CSV':'Choose CSV file'}<input type="file" accept=".csv,text/csv" onChange={selectFile}/></label><button type="button" className="button secondary" onClick={downloadTemplate}><Download size={15}/>Download template</button></div>
    <p className="form-note">Use exactly these columns: <code>symbol,quantity,avg_cost</code>. Your {confirmed} confirmed active companies are eligible; the CSV never adds companies. This import updates only rows in the file; other holdings stay as they are. Maximum 2,000 positions and 1 MB per file.</p>
    {loading&&<p className="portfolio-import-loading"><LoaderCircle size={15}/> {preview?'Saving positions…':'Checking file…'}</p>}
    {error&&<p className="portfolio-import-error" role="alert"><XCircle size={14}/>{error}</p>}
    {preview&&<section className="portfolio-import-preview" aria-label="CSV import preview"><div className="portfolio-import-summary"><div><strong>{preview.accepted_count} of {preview.rows.length} rows ready</strong><span>{preview.message}</span></div><FileSpreadsheet size={18}/></div>
      <div className="portfolio-import-list">{preview.rows.map(row=><article key={`${row.row}-${row.symbol}`} className={row.errors.length?'invalid':''}><div><strong>{row.symbol||'Unrecognized ticker'}</strong><span>{row.name||'Not in the confirmed company list'}</span></div><p>{number(row.quantity)} shares · {dollars(row.avg_cost)} average cost</p>{row.current_quantity!=null&&<small>Current: {number(row.current_quantity)} shares · {dollars(row.current_avg_cost)} average cost</small>}{row.errors.map((message,index)=><small className="portfolio-import-error" key={index}>Row {row.row}: {message}</small>)}</article>)}</div>
      <div className="portfolio-import-confirm"><span>{preview.can_import?'Review the changes above, then confirm the import.':'Fix the CSV errors and preview the file again.'}</span><button type="button" className="button primary" disabled={!preview.can_import||loading||!preview.rows.length} onClick={()=>void commit()}><Check size={15}/>Import {preview.accepted_count} positions <ArrowRight size={14}/></button></div>
    </section>}
  </div>;
}
