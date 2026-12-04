import { useCallback, useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { request } from './api';
import { groupResults, parseTags, searchPath, tagProblem, MIN_QUERY, SEARCH_SCOPES, type SavedSearch, type SearchResult, type SearchScope } from './roundSixLogic';
import './round-six.css';

const SCOPE_LABEL: Record<SearchScope, string> = { all: 'Everything', tickers: 'Tickers', notes: 'Notes', events: 'Events', alerts: 'Alerts' };

/** "Search everything": service-wide search over saved tickers, Folio notes, events and alerts, plus saved searches. */
export default function RoundSixSearch({ onCompany, isTracked, timezone }: { onCompany: (symbol: string) => void; isTracked: (symbol: string) => boolean; timezone: string }) {
  const [query, setQuery] = useState('');
  const [scope, setScope] = useState<SearchScope>('all');
  const [result, setResult] = useState<{ path: string; data: SearchResult | null; error: string } | null>(null);
  const [saved, setSaved] = useState<SavedSearch[] | null>(null);
  const [savedError, setSavedError] = useState('');
  const [name, setName] = useState('');
  const [message, setMessage] = useState('');
  const path = searchPath(query, scope);

  useEffect(() => {
    if (!path) return;
    let live = true;
    const timer = window.setTimeout(() => {
      request<SearchResult>(path).then(data => live && setResult({ path, data, error: '' }), (error: Error) => live && setResult({ path, data: null, error: error.message || 'Search is unavailable.' }));
    }, 300);
    return () => { live = false; window.clearTimeout(timer); };
  }, [path]);

  const loadSaved = useCallback(() => request<{ searches: SavedSearch[] }>('/api/saved-searches').then(d => { setSaved(d.searches); setSavedError(''); }, () => setSavedError('Saved searches could not be loaded.')), []);
  useEffect(() => { void loadSaved(); }, [loadSaved]);

  const current = result && result.path === path ? result : null;
  const groups = groupResults(current?.data ?? null, timezone);

  async function save() {
    const q = query.trim();
    if (!q || !name.trim()) { setMessage('Type a search and a name first.'); return; }
    if (q.length < MIN_QUERY) { setMessage(`Type at least ${MIN_QUERY} characters to save a search.`); return; }
    if ((saved ?? []).some(item => item.name.toLowerCase() === name.trim().toLowerCase() && item.query === q && item.scope === scope)) { setMessage('That search is already saved.'); return; }
    try { await request('/api/saved-searches', { name: name.trim(), query: q, scope }); setName(''); setMessage(`Saved “${name.trim()}”.`); void loadSaved(); }
    catch (error) { setMessage((error as Error).message || 'Could not save this search.'); } // the service explains the 50-search limit itself
  }
  async function remove(item: SavedSearch) {
    try { await request(`/api/saved-searches/${encodeURIComponent(item.id)}`, undefined, 'DELETE'); setMessage(`Deleted “${item.name}”.`); void loadSaved(); }
    catch (error) { setMessage((error as Error).message || 'Could not delete this search.'); }
  }

  return <section className="r6-search" aria-labelledby="r6-search-title">
    <h3 id="r6-search-title">Search everything</h3>
    <p className="r6-hint">Searches the service: tickers, Folio notes, events and alerts.</p>
    <input type="search" className="r6-input" aria-label="Search everything in Folio" placeholder={`At least ${MIN_QUERY} characters`} value={query} maxLength={100} onChange={event => { setQuery(event.target.value); setMessage(''); }}/>
    <div className="r6-scopes" role="group" aria-label="Search scope">
      {SEARCH_SCOPES.map(value => <button key={value} type="button" aria-pressed={scope === value} className={scope === value ? 'selected' : ''} onClick={() => setScope(value)}>{SCOPE_LABEL[value]}</button>)}
    </div>
    <div className="r6-results" aria-live="polite" aria-busy={!!path && !current}>
      {!path ? null
        : !current ? <p className="r6-empty">Searching…</p>
          : current.error ? <p className="r6-error" role="alert">{current.error}</p>
            : !groups.length ? <p className="r6-empty">No matches for “{query.trim()}”.</p>
              : groups.map(group => <div key={group.label} className="r6-group">
                <h4>{group.label}</h4>
                <ul>{group.rows.map(row => <li key={row.key}>
                  {row.symbol && isTracked(row.symbol) ? <button type="button" onClick={() => onCompany(row.symbol!)}><RowBody {...row}/></button> : <div className="r6-row"><RowBody {...row}/></div>}
                </li>)}</ul>
              </div>)}
    </div>
    <div className="r6-saved">
      <h4>Saved searches</h4>
      <div className="r6-save-form">
        <input aria-label="Name for this search" placeholder="Name this search" value={name} maxLength={80} onChange={event => setName(event.target.value)} onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); void save(); } }}/>
        <button type="button" className="button secondary" onClick={() => void save()} disabled={!query.trim()}>Save search</button>
      </div>
      {savedError ? <p className="r6-error">{savedError}</p>
        : saved === null ? null
          : !saved.length ? <p className="r6-empty">No saved searches yet.</p>
            : <ul className="r6-chips">{saved.map(item => <li key={item.id}>
              <button type="button" className="r6-chip" title={`${item.query} · ${SCOPE_LABEL[item.scope] ?? item.scope}`} onClick={() => { setQuery(item.query); setScope(item.scope); setMessage(''); }}>{item.name}</button>
              <button type="button" className="r6-chip-x" aria-label={`Delete saved search ${item.name}`} onClick={() => void remove(item)}><X size={12}/></button>
            </li>)}</ul>}
      <p className="r6-status" role="status">{message}</p>
    </div>
  </section>;
}

function RowBody({ title, detail, date }: { title: string; detail: string; date?: string | null }) {
  return <><span className="r6-row-copy"><strong>{title}</strong>{detail && <small>{detail}</small>}</span>{date !== undefined && <span className="r6-date">{date ?? '—'}</span>}</>;
}

/** Note and tags saved by the Folio service (backed up and exported), unlike the device-only private note beside it. */
export function FolioNote({ symbol }: { symbol: string }) {
  const [note, setNote] = useState('');
  const [tags, setTags] = useState('');
  const [state, setState] = useState<'loading' | 'ready' | 'unavailable'>('loading');
  const [message, setMessage] = useState('');
  const [saving, setSaving] = useState(false);
  const [stored, setStored] = useState(false);

  useEffect(() => {
    let live = true;
    request<{ notes: { note: string; tags: string[] }[] }>(`/api/notes?symbol=${encodeURIComponent(symbol)}`).then(d => {
      if (!live) return;
      setStored(d.notes.length > 0); setNote(d.notes[0]?.note ?? ''); setTags((d.notes[0]?.tags ?? []).join(', ')); setState('ready');
    }, () => live && setState('unavailable'));
    return () => { live = false; };
  }, [symbol]);

  const parsed = parseTags(tags);
  const problem = tagProblem(parsed);
  async function save() {
    if (problem) { setMessage(problem); return; }
    setSaving(true);
    try { const r = await request<{ removed: boolean }>('/api/notes', { symbol, note, tags: parsed }); setStored(!r.removed); setMessage(r.removed ? 'Cleared in Folio.' : 'Saved in Folio.'); }
    catch (error) { setMessage((error as Error).message || 'Could not save. Your text is still here.'); }
    finally { setSaving(false); }
  }

  return <section className="r6-note" aria-label={`Folio note and tags for ${symbol}`}>
    <h4><span>Saved in Folio (backed up and exported)</span><small>{state === 'loading' ? 'Loading…' : state === 'unavailable' ? 'Unavailable' : stored ? 'Saved' : 'None yet'}</small></h4>
    {state === 'unavailable' ? <p className="r6-error">The service did not answer, so the Folio note cannot be shown right now.</p> : <>
      <textarea aria-label={`Folio note for ${symbol}`} rows={3} maxLength={5000} value={note} disabled={state !== 'ready'} placeholder="Saved by the service, included in backups and the notes export" onChange={event => { setNote(event.target.value); setMessage(''); }}/>
      <input aria-label={`Tags for ${symbol}, separated by commas`} placeholder="Tags, separated by commas" value={tags} disabled={state !== 'ready'} onChange={event => { setTags(event.target.value); setMessage(''); }}/>
      {parsed.length > 0 && <ul className="r6-chips" aria-label="Tags">{parsed.map(tag => <li key={tag}><span className="r6-chip">{tag}</span></li>)}</ul>}
      <div className="r6-note-actions"><button type="button" className="button secondary" disabled={state !== 'ready' || saving} onClick={() => void save()}>{saving ? 'Saving…' : 'Save'}</button><p className="r6-status" role="status">{message}</p></div>
    </>}
  </section>;
}
