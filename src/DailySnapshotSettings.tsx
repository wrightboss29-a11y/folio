import { useCallback, useEffect, useState } from 'react';
import { FileText } from 'lucide-react';
import { request } from './api';
import { snapshotStatusLine, snapshotView, type SnapshotView } from './snapshotSettingsLogic';
import './daily-snapshot.css';

/** Settings panel for the daily after-close snapshot file: a switch, the output folder, a write-now button and the last result. */
export default function DailySnapshotSettings({ toast, toastError }: { toast: (s: string) => void; toastError: (s: string) => void }) {
  const [view, setView] = useState<SnapshotView | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [folder, setFolder] = useState('');
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => request<unknown>('/api/daily-snapshot').then(raw => {
    const next = snapshotView(raw);
    setView(next);
    if (next) { setEnabled(next.enabled); setFolder(next.folder); }
  }, () => setView(null)), []);
  useEffect(() => { void load(); }, [load]);
  if (!view) return null;  // an older service has no snapshot route
  const act = async (run: () => Promise<unknown>, done: string) => {
    setBusy(true);
    try { await run(); await load(); toast(done); } catch (e) { toastError((e as Error).message); } finally { setBusy(false); }
  };
  const dirty = enabled !== view.enabled || folder.trim() !== view.folder;
  return <section className="panel settings-panel dsnap-panel" aria-labelledby="dsnap-title">
    <div className="panel-heading"><div><h2 id="dsnap-title"><FileText size={18}/>Daily snapshot file</h2><p>After each close, write one small file of your watchlist for reports to read.</p></div><span className={'tag ' + (view.enabled ? 'green' : 'neutral')}>{view.enabled ? 'On' : 'Off'}</span></div>
    <div className="settings-body">
      <label className="checkbox-label"><input type="checkbox" checked={enabled} disabled={busy} onChange={e => setEnabled(e.target.checked)}/><span>Write the snapshot once after each market close</span></label>
      <label className="dsnap-field">Folder<input type="text" value={folder} disabled={busy} placeholder="/Users/you/Google Drive/Folio" spellCheck={false} onChange={e => setFolder(e.target.value)}/></label>
      <div className="dsnap-actions">
        <button type="button" className="button" disabled={busy || !dirty} onClick={() => void act(() => request('/api/settings', { daily_snapshot_enabled: enabled, daily_snapshot_folder: folder.trim() }), 'Snapshot settings saved')}>Save</button>
        <button type="button" className="button secondary" disabled={busy || dirty || !view.folder} onClick={() => void act(() => request('/api/daily-snapshot/run', {}), 'Snapshot written')}>Write now</button>
      </div>
      <p className="form-note" role="status">{snapshotStatusLine(view)}{view.lastAttempt ? ` Last checked ${view.lastAttempt.slice(0, 16).replace('T', ' ')} UTC.` : ''}</p>
      <p className="form-note">Writes a dated JSON and Markdown file plus a "latest" copy, from your saved daily closes, events and SEC filings only. The folder must be outside Folio's own data folder. Nothing is uploaded; a synced folder (Google Drive, Dropbox) shares it.</p>
    </div>
  </section>;
}
