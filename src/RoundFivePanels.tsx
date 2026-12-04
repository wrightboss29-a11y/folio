import { useEffect, useState } from 'react';
import { Archive, RotateCcw, Upload } from 'lucide-react';
import { request } from './api';
import { useFolioJson } from './useFolioJson';
import { archiveCandidates, gapCauses, HISTORY_RANGES, historyChart, historyCsv, pathOf, type HistoryData } from './roundFiveLogic';
import { downloadText } from './chartExport';
import type { Instrument } from './types';
import './insight-panels.css';
import './round-five-panels.css';

const W = 600, H = 160;

export function PortfolioValueHistory() {
  const [days, setDays] = useState(90);
  const { data, loading } = useFolioJson<HistoryData>(`/api/portfolio/history?days=${days}`);
  const chart = historyChart(data, W, H);
  const causes = gapCauses(data);
  return <section className="panel insight-panel r5-history" aria-label="Value over time">
    <div className="insight-head"><div><h2>Value over time</h2><p>Today's quantities at each saved daily close. Dates missing a close are left as gaps.</p></div>
      <div className="r5-ranges" role="group" aria-label="Range">{HISTORY_RANGES.map(r =>
        <button type="button" key={r.days} className={'r5-range' + (days === r.days ? ' active' : '')} aria-pressed={days === r.days} onClick={() => setDays(r.days)}>{r.label}</button>)}</div></div>
    {loading ? <p className="insight-empty" role="status">Loading value history…</p>
      : !chart ? <p className="insight-empty">Value history is unavailable right now.</p>
        : !data?.points?.length ? <p className="insight-empty">No value history yet. It appears once you have holdings with saved daily closes.</p>
          : !chart.summary ? <p className="insight-empty">No date in this range has a saved close for every holding, so there is nothing to draw.</p>
            : <>
              <svg className={`r5-chart r5-${chart.tone}`} viewBox={`-4 -4 ${W + 8} ${H + 8}`} preserveAspectRatio="none" role="img" aria-label={chart.summary}>
                {chart.segments.map((run, i) => run.length > 1
                  ? <path key={i} d={pathOf(run)} vectorEffect="non-scaling-stroke" />
                  : <circle key={i} cx={run[0].x} cy={run[0].y} r={3} />)}
              </svg>
              <p className="r5-summary">{chart.summary}</p>
              {causes.length > 0 && <p className="r5-summary">No close on those dates for: {causes.slice(0, 3).map(c => `${c.symbol} (${c.dates} date${c.dates === 1 ? '' : 's'})`).join(', ')}{causes.length > 3 ? ` and ${causes.length - 3} more` : ''}.</p>}
              <button type="button" className="text-button" onClick={() => downloadText(historyCsv(data), `folio-value-history-${days}d.csv`)}>Export this range as CSV</button>
            </>}
    {data?.note && <p className="insight-note">{data.note}</p>}
  </section>;
}

type ImportResult = { dry_run: boolean; new: { symbol: string; name: string; groups: string[]; name_missing: boolean }[]; skipped: { symbol: string; reason: string }[]; errors: { row: number; symbol: string | null; message: string }[]; error_count?: number; applied: number; note?: string };

export function ImportWatchlistCsv({ onChanged }: { onChanged?: () => void }) {
  const [csv, setCsv] = useState('');
  const [file, setFile] = useState('');
  const [preview, setPreview] = useState<ImportResult | null>(null);
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const send = async (text: string, dry_run: boolean) => {
    setBusy(true);
    try {
      const r = await request<ImportResult>('/api/import/watchlist-csv', { csv: text, dry_run });
      if (dry_run) { setPreview(r); setStatus(''); }
      else { setPreview(null); setCsv(''); setStatus(`Added ${r.applied} ticker${r.applied === 1 ? '' : 's'} as unconfirmed.`); onChanged?.(); }
    } catch (e) { setStatus((e as Error).message || 'The import is unavailable right now.'); }
    setBusy(false);
  };
  const choose = async (f: File | undefined) => {
    setPreview(null); setStatus('');
    if (!f) return;
    try { const text = await f.text(); setCsv(text); setFile(f.name); await send(text, true); }
    catch { setStatus('That file could not be read.'); }
  };
  const reset = () => { setPreview(null); setCsv(''); setStatus(''); };
  return <section className="panel insight-panel r5-import" aria-label="Import watchlist from CSV">
    <div className="insight-head"><div><h2>Import watchlist from CSV</h2><p>A column named symbol or ticker, with optional name and groups (separated by ; or |). You see a preview first; nothing is added until you choose Import now.</p></div>
      <label className="button secondary r5-file"><Upload size={15} />Choose CSV file<input type="file" accept=".csv,text/csv" disabled={busy} onChange={e => { void choose(e.target.files?.[0]); e.target.value = ''; }} /></label></div>
    {busy && <p className="insight-empty" role="status">Checking…</p>}
    {preview && <div className="r5-preview">
      <p className="r5-summary">{file}: {preview.new.length} would be added, {preview.skipped.length} skipped, {preview.error_count ?? preview.errors.length} with problems{(preview.error_count ?? 0) > preview.errors.length ? ` (first ${preview.errors.length} shown)` : ''}.</p>
      {preview.new.length > 0 && <><h3>Would be added</h3><ul className="r5-list">{preview.new.map(n => <li key={n.symbol}><strong>{n.symbol}</strong><span>{n.name_missing ? 'No name in file; shown as the ticker' : n.name}{n.groups.length ? ` · ${n.groups.join(', ')}` : ''}</span></li>)}</ul></>}
      {preview.skipped.length > 0 && <><h3>Skipped</h3><ul className="r5-list">{preview.skipped.map((s, i) => <li key={s.symbol + i}><strong>{s.symbol}</strong><span>{s.reason}</span></li>)}</ul></>}
      {preview.errors.length > 0 && <><h3>Problems</h3><ul className="r5-list r5-errors">{preview.errors.map(e => <li key={e.row}><strong>Row {e.row}{e.symbol ? ` · ${e.symbol}` : ''}</strong><span>{e.message}</span></li>)}</ul>
        <p className="insight-empty">Fix these rows and choose the file again; nothing can be imported while a row has a problem.</p></>}
      {preview.note && <p className="insight-note">{preview.note}</p>}
      <div className="r5-actions">
        <button type="button" className="button primary" disabled={busy || !preview.new.length || preview.errors.length > 0} onClick={() => void send(csv, false)}>Import now</button>
        <button type="button" className="button secondary" disabled={busy} onClick={reset}>Cancel</button>
      </div>
    </div>}
    {status && <p className="insight-empty" role="alert">{status}</p>}
  </section>;
}

type BulkResult = { action: string; changed: string[]; skipped: { symbol: string; reason: string }[]; undo: { action: 'archive' | 'restore'; symbols: string[] } };
type ArchivedRow = { symbol: string; name: string; archived_at: string | null };

export function ArchivedTickers({ instruments, onChanged }: { instruments: Instrument[]; onChanged?: () => void }) {
  const [rows, setRows] = useState<ArchivedRow[] | null | undefined>(undefined);
  const [selected, setSelected] = useState<string[]>([]);
  const [confirming, setConfirming] = useState(false);
  const [result, setResult] = useState<BulkResult | null>(null);
  const [status, setStatus] = useState('');
  const [busy, setBusy] = useState(false);
  const load = () => request<{ archived: ArchivedRow[] }>('/api/instruments/archived').then(d => setRows(Array.isArray(d.archived) ? d.archived : null), () => setRows(null));
  useEffect(() => { void load(); }, []);
  const candidates = archiveCandidates(instruments);
  const run = async (action: 'archive' | 'restore', symbols: string[]) => {
    setBusy(true); setStatus('');
    try {
      const r = await request<BulkResult>('/api/instruments/bulk', { action, symbols });
      setResult(r); setSelected([]); setConfirming(false);
      onChanged?.(); await load();
    } catch (e) { setStatus((e as Error).message || 'That change is unavailable right now.'); }
    setBusy(false);
  };
  const toggle = (s: string) => setSelected(list => list.includes(s) ? list.filter(x => x !== s) : [...list, s]);
  const verb = (a: string) => a === 'archive' ? 'Archived' : 'Restored';
  return <section className="panel insight-panel r5-archive" aria-label="Archived tickers">
    <div className="insight-head"><div><h2>Archived tickers</h2><p>Archived tickers leave your lists but keep their saved data. Restoring puts back the status they had.</p></div></div>
    {rows === undefined ? <p className="insight-empty" role="status">Loading archived tickers…</p>
      : rows === null ? <p className="insight-empty">The archived list is unavailable right now.</p>
        : !rows.length ? <p className="insight-empty">Nothing is archived.</p>
          : <ul className="r5-list">{rows.map(r => <li key={r.symbol}><strong>{r.symbol}</strong><span>{r.name}{r.archived_at ? ` · archived ${r.archived_at.slice(0, 10)}` : ''}</span>
            <button type="button" className="button secondary r5-row-action" disabled={busy} aria-label={`Restore ${r.symbol}`} onClick={() => void run('restore', [r.symbol])}><RotateCcw size={14} />Restore</button></li>)}</ul>}
    <div role="status">{result && <div className="r5-result">
      <p className="r5-summary">{result.changed.length ? `${verb(result.action)} ${result.changed.join(', ')}.` : `Nothing was ${result.action === 'archive' ? 'archived' : 'restored'}.`}</p>
      {result.skipped.length > 0 && <ul className="r5-list">{result.skipped.map(s => <li key={s.symbol}><strong>{s.symbol}</strong><span>{s.reason}</span></li>)}</ul>}
      {result.undo.symbols.length > 0 && <button type="button" className="button secondary" disabled={busy} onClick={() => void run(result.undo.action, result.undo.symbols)}><RotateCcw size={14} />Undo</button>}
    </div>}</div>
    <details className="r5-bulk">
      <summary>Archive several tickers</summary>
      {!candidates.length ? <p className="insight-empty">No tickers to archive. Tickers with a current holding cannot be archived.</p> : <>
        <p className="insight-empty">Tickers with a current holding are not listed; remove the holding first.</p>
        <fieldset className="r5-pick" disabled={busy || confirming}><legend className="r5-sr">Tickers to archive</legend>
          {candidates.map(i => <label key={i.symbol}><input type="checkbox" checked={selected.includes(i.symbol)} onChange={() => toggle(i.symbol)} /><strong>{i.symbol}</strong><span>{i.name}</span></label>)}
        </fieldset>
        {confirming
          ? <div className="r5-confirm" role="alertdialog" aria-label="Confirm archive"><p>Archive {selected.length} ticker{selected.length === 1 ? '' : 's'} ({selected.join(', ')})? You can undo or restore them later.</p>
            <div className="r5-actions"><button type="button" className="button primary" disabled={busy} autoFocus onClick={() => void run('archive', selected)}><Archive size={14} />Archive</button>
              <button type="button" className="button secondary" disabled={busy} onClick={() => setConfirming(false)}>Cancel</button></div></div>
          : <div className="r5-actions"><button type="button" className="button secondary" disabled={!selected.length || selected.length > 100 || busy} onClick={() => setConfirming(true)}><Archive size={14} />Archive selected ({selected.length})</button>
            {selected.length > 100 && <span className="insight-empty">At most 100 at a time.</span>}</div>}
      </>}
    </details>
    {status && <p className="insight-empty" role="alert">{status}</p>}
  </section>;
}
