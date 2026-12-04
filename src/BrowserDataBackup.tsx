import { useRef, useState } from 'react';
import { Download, Upload } from 'lucide-react';
import { downloadText } from './chartExport';
import { deviceStorage } from './deviceStorage';
import { BROWSER_DATA_KEYS, exportBrowserData, parseBrowserData } from './browserDataLogic';

/** Settings → Data & privacy: save and restore what only this browser holds (notes, reading list, saved views, pins). */
export default function BrowserDataBackup() {
  const [status, setStatus] = useState(''), input = useRef<HTMLInputElement>(null);
  const save = () => {
    const { file, count } = exportBrowserData(deviceStorage());
    if (!count) { setStatus('Nothing is saved in this browser yet.'); return; }
    downloadText(file, `folio-browser-data-${new Date().toISOString().slice(0, 10)}.json`, 'application/json;charset=utf-8');
    setStatus(`Saved ${count} kind${count === 1 ? '' : 's'} of browser data to a file.`);
  };
  const restore = async (file: File | undefined) => {
    if (!file) return;
    const parsed = parseBrowserData(await file.text());
    if ('error' in parsed) { setStatus(parsed.error); return; }
    const names = Object.keys(parsed.items).map(key => BROWSER_DATA_KEYS[key]).join(', ');
    if (!window.confirm(`Replace this browser's ${names} with the ones in this file? What is saved here now will be overwritten.`)) { setStatus('Nothing was changed.'); return; }
    try { for (const [key, value] of Object.entries(parsed.items)) deviceStorage()?.setItem(key, value); setStatus('Restored. Reloading…'); window.setTimeout(() => window.location.reload(), 600); }
    catch { setStatus('This browser would not store the restored data.'); }
  };
  return <section className="panel insight-panel" aria-label="Browser data backup">
    <div className="insight-head"><div><h2>This browser's saved items</h2><p>Notes, the saved-stories reading list, saved news views and pinned companies live only in this browser. Save them to a file to keep or move them; restoring replaces what is here.</p></div>
      <div className="form-actions"><button type="button" className="button secondary" onClick={save}><Download size={15} />Save to file</button>
        <button type="button" className="button secondary" onClick={() => input.current?.click()}><Upload size={15} />Restore from file</button>
        <input ref={input} type="file" accept="application/json,.json" hidden aria-label="Choose a browser data file" onChange={e => { void restore(e.target.files?.[0]); e.target.value = ''; }} /></div></div>
    {status && <p className="insight-empty" role="status">{status}</p>}
  </section>;
}
