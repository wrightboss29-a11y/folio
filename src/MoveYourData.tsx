import { useState } from 'react';
import { request } from './api';
import { databaseImportBody, exportFileName, fileImportBody, importMessage, isMissingEndpoint, parseExportFile, skippedLine, summariseResult, validDatabasePath, type ImportResult } from './moveYourDataLogic';
import './move-your-data.css';

type Source = { kind: 'file'; data: unknown } | { kind: 'db'; path: string };
const run = (s: Source, dry: boolean, overwrite: boolean) => s.kind === 'file'
  ? request<{ result: ImportResult }>('/api/import/apply', fileImportBody(s.data, dry, overwrite))
  : request<{ result: ImportResult }>('/api/import/from-database', databaseImportBody(s.path, dry, overwrite));

/** Settings section: export everything, or import from a file / an old database, always previewing first. */
export default function MoveYourData() {
  const [overwrite, setOverwrite] = useState(false);
  const [source, setSource] = useState<Source | null>(null);
  const [dbPath, setDbPath] = useState('');
  const [result, setResult] = useState<ImportResult | null>(null);
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const fail = (e: unknown) => setMsg(isMissingEndpoint(e) ? 'This Folio service is too old to move data. Update the service first.' : importMessage(e));
  const guard = async (fn: () => Promise<void>) => { setBusy(true); setMsg(''); try { await fn(); } catch (e) { fail(e); } finally { setBusy(false); } };
  const preview = (s: Source) => guard(async () => { setSource(s); setResult(null); setResult((await run(s, true, overwrite)).result); });
  const download = () => guard(async () => {
    const data = await request('/api/export/full');
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
    const a = document.createElement('a'); a.href = url; a.download = exportFileName(); a.click(); URL.revokeObjectURL(url);
    setMsg('Export downloaded. Keep it private: it holds your holdings.');
  });
  const pick = (f?: File) => { if (!f) return; setResult(null); setSource(null); void f.text().then(t => { const p = parseExportFile(f.size, t); if (p.ok) void preview({ kind: 'file', data: p.data }); else setMsg(p.error); }); };
  const apply = () => source && guard(async () => { setResult((await run(source, false, overwrite)).result); setSource(null); });
  return <section className="panel settings-panel move-your-data">
    <div className="panel-heading"><div><h2>Move your data from another Folio</h2><p>Bring tickers, holdings, rules, feeds, settings and interface choices to a new install.</p></div></div>
    <p className="move-note">Not moved: provider keys (re-enter Alpaca keys in Settings, Market data), the access key and sign-in sessions. Nothing is deleted from either Folio.</p>
    <label className="move-check"><input type="checkbox" checked={overwrite} onChange={e => { setOverwrite(e.target.checked); setSource(null); setResult(null); }}/> Overwrite holdings that already exist here</label>
    <p className="move-note">Off by default. When on, imported share counts replace the ones already saved.</p>
    <h3>1. Export from the old Folio</h3>
    <button className="button secondary" disabled={busy} onClick={download}>Download {exportFileName()}</button>
    <h3>2. Import from a file</h3>
    <input type="file" accept="application/json,.json" disabled={busy} onChange={e => { pick(e.target.files?.[0]); e.target.value = ''; }} aria-label="Folio export file"/>
    <h3>3. Import from an old database file (desktop installs)</h3>
    <p className="move-note">Enter the full path of the old folio.sqlite3. The old data folder is usually ~/Library/Application Support/Folio on a Mac and %APPDATA%\Folio on Windows.</p>
    <div className="move-row"><input type="text" value={dbPath} placeholder="Path to the old database file" onChange={e => setDbPath(e.target.value)} aria-label="Old database path"/>
      <button className="button secondary" disabled={busy || !validDatabasePath(dbPath)} onClick={() => preview({ kind: 'db', path: dbPath })}>Preview</button></div>
    {msg && <p role="status" className="move-msg">{msg}</p>}
    {result && <div className="move-result" role="region" aria-label="Import preview">
      {summariseResult(result).map(l => <p key={l}>{l}</p>)}
      {result.skipped?.length > 0 && <ul>{result.skipped.slice(0, 50).map((s, i) => <li key={i}>{skippedLine(s)}</li>)}</ul>}
      {result.warnings?.length > 0 && <ul className="move-warn">{result.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>}
      {result.dry_run && source && <button className="button primary" disabled={busy} onClick={apply}>Import now</button>}
    </div>}
  </section>;
}
