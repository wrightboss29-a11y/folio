import { downloadBlob } from './chartExport';
import { useState } from 'react';
import { Download } from 'lucide-react';
import { request, requestBlob } from './api';
import { useFolioJson } from './useFolioJson';
import { allocationView, alertStripView, backupRows, breadthAsOf, breadthLabel, rangeView, type AlertStatsData, type AllocationData, type BackupData, type BreadthData, type RangeData } from './insightsLogic';
import { BackupCheck } from './RoundTwoPanels';
import './insight-panels.css';

export function PortfolioAllocation() {
  const { data, loading } = useFolioJson<AllocationData>('/api/portfolio/allocation');
  const [status, setStatus] = useState('');
  const view = allocationView(data);
  const exportCsv = async () => {
    try {
      downloadBlob(await requestBlob('/api/export/holdings.csv'), `folio-holdings-${new Date().toISOString().slice(0, 10)}.csv`);
      setStatus('');
    } catch { setStatus('The holdings export is unavailable right now.'); }
  };
  return <section className="panel insight-panel" aria-label="Allocation">
    <div className="insight-head"><div><h2>Allocation by group</h2><p>{view ? `Priced holdings only · total ${view.total}${view.asOf ? ` · oldest price ${view.asOf}` : ''}` : 'Share of priced holdings in each group.'}</p></div>
      <button type="button" className="button secondary" onClick={() => void exportCsv()}><Download size={15} />Export holdings CSV</button></div>
    {loading ? <p className="insight-empty" role="status">Loading allocation…</p>
      : !view || !view.rows.length ? <p className="insight-empty">No allocation to show — add holdings with saved prices.</p>
        : <ul className="alloc-list">{view.rows.map(row => <li key={row.name}>
          <div className="alloc-label"><strong>{row.name}</strong><span>{row.percent} · {row.value}{row.count != null ? ` · ${row.count} holding${row.count === 1 ? '' : 's'}` : ''}</span></div>
          <div className="alloc-track" aria-hidden="true"><i style={{ width: `${row.width}%` }} /></div></li>)}</ul>}
    {view?.unpriced ? <p className="insight-note">{view.unpricedNote}{view.unpricedNames ? ` (${view.unpricedNames})` : ''}.</p> : null}
    {status && <p className="insight-note" role="alert">{status}</p>}
  </section>;
}

export function Range52Week({ symbol }: { symbol: string }) {
  const { data, loading } = useFolioJson<RangeData>(`/api/instruments/${encodeURIComponent(symbol)}/range`);
  const view = rangeView(data);
  return <div className="range-52w" role="group" aria-label="52-week range">
    <strong>52-week range</strong>
    {loading ? <span className="insight-empty">Loading…</span>
      : !view ? <span className="insight-empty">—</span>
        : !view.ready ? <span className="insight-empty">{view.message}</span>
          : <><div className="range-track" role="img" aria-label={view.summary}><i className="range-marker" style={{ left: `${view.position}%` }} /></div>
            <div className="range-ends"><span>Low {view.low}</span><span>Last {view.last}</span><span>High {view.high}</span></div>
            <div className="range-ends"><span>{view.fromLow} from low</span><span>{view.fromHigh} from high</span></div>
            <small className="range-basis">{view.basis}</small></>}
  </div>;
}

export function AlertStrip() {
  const { data } = useFolioJson<AlertStatsData>('/api/alerts/stats?days=30');
  const view = alertStripView(data);
  if (!view) return null;
  return <section className="panel insight-panel" aria-label="Alerts in the last 30 days">
    <div className="insight-head"><div><h2>Last 30 days</h2><p>{view.summary}</p></div></div>
    {view.total > 0 && view.bars.length > 0 && <div className="alert-strip" role="img" aria-label={view.summary}>{view.bars.map(b => <i key={b.date} title={`${b.date}: ${b.count}`} style={{ height: `${b.height}%` }} data-empty={b.count ? undefined : 'true'} />)}</div>}
    {view.kinds.length > 0 && <ul className="alert-kinds">{view.kinds.map(k => <li key={k.kind}>{k.kind} <b>{k.count}</b></li>)}</ul>}
  </section>;
}

export function BreadthChip() {
  const { data } = useFolioJson<BreadthData>('/api/market/breadth');
  const label = breadthLabel(data);
  return label ? <span className="breadth-chip" title="Saved daily changes across tracked companies">{label}{breadthAsOf(data) ? ` · as of ${breadthAsOf(data)}` : ''}</span> : null;
}

export function LocalBackups({ timezone }: { timezone?: string }) {
  const [refreshed, setRefreshed] = useState(0), [making, setMaking] = useState(false), [note, setNote] = useState('');
  const { data, loading } = useFolioJson<BackupData[]>(`/api/backups?n=${refreshed}`);
  const rows = backupRows(data, timezone);
  const backUpNow = async () => {
    setMaking(true); setNote('');
    try { await request('/api/backups/now', {}); setNote('Backup saved.'); setRefreshed(n => n + 1); }
    catch (e) { setNote((e as Error).message || 'Could not make a backup.'); }
    setMaking(false);
  };
  return <section className="panel settings-panel insight-panel" aria-label="Local backups">
    <div className="panel-heading"><h2>Local backups</h2></div>
    <div className="settings-body">
      {loading ? <p className="insight-empty" role="status">Loading backups…</p>
        : !rows ? <p className="insight-empty">Backups are unavailable right now.</p>
          : !rows.length ? <p className="insight-empty">No backups yet.</p>
            : <ul className="backup-list">{rows.map(r => <li key={r.name}><strong>{r.name}</strong><span>{r.size} · {r.date}</span><BackupCheck name={r.name} /></li>)}</ul>}
      <p className="form-note">A snapshot is taken once a day when the service starts, and the newest 7 are kept next to your data. "Back up now" adds one more, named "-manual"; the newest 5 of those are kept.</p>
      <div className="form-actions"><button type="button" className="button secondary" disabled={making} onClick={() => void backUpNow()}>{making ? 'Backing up…' : 'Back up now'}</button>{note && <span role="status">{note}</span>}</div>
    </div>
  </section>;
}
