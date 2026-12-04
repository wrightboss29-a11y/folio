import { useState } from 'react';
import { dateKeyInTimeZone } from './calendar';
import { useFolioJson } from './useFolioJson';
import { filterNotes, tagCounts, type SavedNote } from './notesBrowserLogic';
import './insight-panels.css';
import './notes-browser.css';

export default function NotesBrowser({ onCompany, timezone }: { onCompany: (symbol: string) => void; timezone: string }) {
  const { data, loading } = useFolioJson<{ notes: SavedNote[] }>('/api/notes');
  const [tag, setTag] = useState<string | null>(null);
  const notes = data?.notes ?? [];
  const chips = tagCounts(notes);
  const shown = filterNotes(notes, tag);
  return <section className="panel insight-panel nb-panel" aria-label="Saved notes">
    <div className="insight-head"><div><h2>Saved notes</h2>
      <p>Notes saved in Folio. Private notes kept only on this device are not listed here.</p></div></div>
    {loading ? <p className="insight-empty" role="status">Loading notes…</p>
      : !data ? <p className="insight-empty">Saved notes are unavailable right now.</p>
        : !notes.length ? <p className="insight-empty">No saved notes yet</p>
          : <>
            {chips.length > 0 && <div className="nb-chips" role="group" aria-label="Filter by tag">
              <button type="button" className="button secondary" aria-pressed={tag === null} onClick={() => setTag(null)}>All ({notes.length})</button>
              {chips.map(c => <button type="button" key={c.tag} className="button secondary" aria-pressed={tag?.toLowerCase() === c.tag.toLowerCase()} onClick={() => setTag(c.tag)}>{c.tag} ({c.count})</button>)}
            </div>}
            <ul className="nb-list">{shown.map(n => <li key={n.symbol}>
              <div className="nb-top"><strong>{n.symbol}</strong><span className="nb-date">Updated {dateKeyInTimeZone(new Date(n.updated_at), timezone)}</span>
                <button type="button" className="text-button" aria-label={`Open ${n.symbol}`} onClick={() => onCompany(n.symbol)}>Open {n.symbol}</button></div>
              {n.note && <p className="nb-text">{n.note}</p>}
              {n.tags.length > 0 && <div className="nb-tags">{n.tags.map(t => <span className="nb-tag" key={t}>{t}</span>)}</div>}
            </li>)}</ul>
          </>}
  </section>;
}
