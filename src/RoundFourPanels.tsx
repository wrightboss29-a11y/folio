import { downloadText } from './chartExport';
import { deviceStorage } from './deviceStorage';
import { readNotes } from './tickerNotesLogic';
import { useState } from 'react';
import { Download } from 'lucide-react';
import { requestBlob } from './api';
import { useFolioJson } from './useFolioJson';
import { groupsView, privateNotesMarkdown, type GroupPerfData } from './roundFourLogic';
import SymbolLink, { type CompanyLink } from './SymbolLink';
import './insight-panels.css';
import './round-four-panels.css';

export function GroupsToday({ link }: { link?: CompanyLink }) {
  const { data, loading } = useFolioJson<GroupPerfData>('/api/groups/performance');
  const rows = groupsView(data);
  return <section className="panel insight-panel r4-groups" aria-label="Groups today">
    <div className="insight-head"><div><h2>Groups today</h2><p>Average day change of priced companies in each group{data?.as_of ? ` · as of ${data.as_of}` : ''}.</p></div></div>
    {loading ? <p className="insight-empty" role="status">Loading groups…</p>
      : !rows ? <p className="insight-empty">Group performance is unavailable right now.</p>
        : !rows.length ? <p className="insight-empty">No groups yet.</p>
          : <ul className="r4-rows">{rows.map(r => <li key={r.name}>
            <strong className="r4-name">{r.name}</strong>
            <b className={`r4-avg r4-${r.tone}`}>{r.text}</b>
            <small>{r.priced}</small>
            <span className="r4-movers">
              <span>Best <span className={`r4-${r.best?.tone ?? 'none'}`}>{r.best ? <><SymbolLink symbol={r.best.symbol} link={link}/> {r.best.text}</> : '—'}</span></span>
              <span>Worst <span className={`r4-${r.worst?.tone ?? 'none'}`}>{r.worst ? <><SymbolLink symbol={r.worst.symbol} link={link}/> {r.worst.text}</> : '—'}</span></span>
            </span>
          </li>)}</ul>}
  </section>;
}

export function ExportNotes() {
  const [status, setStatus] = useState('');
  const run = async () => {
    try {
      // Private notes live only in this browser; they are added here, in the browser, and never sent to the service.
      // The device's notes are still exported when the service cannot be reached.
      const saved = await requestBlob('/api/notes/export.md').then(b => b.text(), () => '# Folio notes\n\nThe service was not reachable; only this device\'s notes are included.\n');
      downloadText(saved.trimEnd() + '\n\n' + privateNotesMarkdown(readNotes(deviceStorage())), 'folio-notes.md', 'text/markdown;charset=utf-8');
      setStatus('');
    } catch { setStatus('The notes export is unavailable right now.'); }
  };
  return <section className="panel insight-panel" aria-label="Notes export">
    <div className="insight-head"><div><h2>Notes</h2><p>Download notes saved in Folio, plus the private notes on this device, as one Markdown file.</p></div>
      <button type="button" className="button secondary" onClick={() => void run()}><Download size={15} />Export notes (Markdown)</button></div>
    {status && <p className="insight-empty" role="alert">{status}</p>}
  </section>;
}
