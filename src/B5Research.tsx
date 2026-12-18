import { useState, type ChangeEvent } from 'react';
import { request } from './api';
import { useFolioJson } from './useFolioJson';
import { savedDateLabel } from './newsDates';
import { calendarDateKey } from './calendar';
import { exportUiPrefs, highlightParts, notesMarkdown, parseUiPrefs, safeHttpUrl, sparkPoints, weekChange } from './b5-research-logic';
import './b5-research.css';

type Headline = { id: string; symbol: string; title: string; url: string; published_at: string; source: string };

export function downloadFile(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement('a');
  link.href = url; link.download = name;
  document.body.appendChild(link); link.click(); link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const Unavailable = ({ what }: { what: string }) => <p className="b5-empty">{what} is unavailable right now.</p>;
const Loading = () => <p className="b5-empty" role="status">Loading…</p>;
const Open = ({ symbol, onCompany }: { symbol: string; onCompany?: (s: string) => void }) =>
  onCompany ? <button type="button" className="text-button b5-symbol" onClick={() => onCompany(symbol)}>{symbol}</button> : <strong className="b5-symbol">{symbol}</strong>;

function NewsActivity({ timezone, onCompany }: { timezone: string; onCompany?: (s: string) => void }) {
  const [showAll, setShowAll] = useState(false);
  const { data, loading } = useFolioJson<{ days: number; start: string; end: string; symbols: { symbol: string; name: string; counts: number[]; total: number }[] }>(`/api/b5/news-daily?days=30&tz=${encodeURIComponent(timezone)}`);
  const rows = data?.symbols ?? [];
  return <section className="panel b5-panel" aria-labelledby="b5-activity">
    <h2 id="b5-activity">Saved news by company · 30 days</h2>
    <p>Saved headlines per day for each company, and the last 7 days against the 7 before. Counts describe what Folio saved, not how much was published.</p>
    {loading ? <Loading/> : !data ? <Unavailable what="Saved news activity"/> : !rows.length ? <p className="b5-empty">No saved company news in the last 30 days.</p> : <>
      <div className="b5-scroll" tabIndex={0} role="region" aria-label="Saved news by company"><table className="b5-table"><thead><tr><th scope="col">Company</th><th scope="col">{data.start} to {data.end}</th><th scope="col">30 days</th><th scope="col">Last 7 days</th><th scope="col">7 days before</th></tr></thead>
        <tbody>{(showAll ? rows : rows.slice(0, 15)).map(row => { const week = weekChange(row.counts); return <tr key={row.symbol}>
          <td><Open symbol={row.symbol} onCompany={onCompany}/> <small>{row.name}</small></td>
          <td><svg className="b5-spark" viewBox="0 0 120 24" width="120" height="24" role="img" aria-label={`${row.total} saved items over 30 days`}><polyline points={sparkPoints(row.counts)}/></svg></td>
          <td>{row.total}</td><td>{week.thisWeek}</td><td>{week.lastWeek}</td></tr>; })}</tbody></table></div>
      {rows.length > 15 && <button type="button" className="text-button" onClick={() => setShowAll(v => !v)}>{showAll ? 'Show fewer' : `Show all ${rows.length}`}</button>}
    </>}
  </section>;
}

function NewsHours({ timezone }: { timezone: string }) {
  const { data, loading } = useFolioJson<{ days: number; hours: number[]; date_only: number }>(`/api/b5/news-hours?days=30&tz=${encodeURIComponent(timezone)}`);
  const max = Math.max(1, ...(data?.hours ?? []));
  const total = data ? data.hours.reduce((a, b) => a + b, 0) : 0;
  return <section className="panel b5-panel" aria-labelledby="b5-hours">
    <h2 id="b5-hours">When saved news arrives</h2>
    <p>Saved headlines by hour of publication over 30 days, in {timezone}.</p>
    {loading ? <Loading/> : !data ? <Unavailable what="Publication times"/> : !total ? <p className="b5-empty">No saved headlines with a publication time in the last 30 days.</p> : <>
      <ol className="b5-hours" aria-label="Saved headlines per hour">{data.hours.map((n, h) => <li key={h} title={`${String(h).padStart(2, '0')}:00 · ${n}`}>
        <span className="b5-hour-bar" style={{ height: `${Math.round((n / max) * 100)}%` }}/><small>{h % 6 === 0 ? String(h).padStart(2, '0') : ''}</small><span className="sr-only">{String(h).padStart(2, '0')}:00, {n} saved</span></li>)}</ol>
      {data.date_only > 0 && <small>{data.date_only} saved items carry a date only and are not counted by hour.</small>}
    </>}
  </section>;
}

function HeadlineSearch({ timezone, onCompany }: { timezone: string; onCompany?: (s: string) => void }) {
  const [draft, setDraft] = useState(''), [query, setQuery] = useState('');
  const { data, loading } = useFolioJson<{ items: Headline[]; has_more: boolean }>(query ? `/api/b5/headlines?days=90&q=${encodeURIComponent(query)}` : null);
  return <section className="panel b5-panel" aria-labelledby="b5-search">
    <h2 id="b5-search">Search saved headlines</h2>
    <form className="b5-row" onSubmit={event => { event.preventDefault(); setQuery(draft.trim()); }}>
      <label>Words in the headline <input type="search" value={draft} minLength={2} maxLength={100} onChange={event => setDraft(event.target.value)}/></label>
      <button type="submit" className="button secondary" disabled={draft.trim().length < 2}>Search</button>
    </form>
    {!query ? <p className="b5-empty">Type at least two characters to search saved headlines from the last 90 days.</p>
      : loading ? <Loading/> : !data ? <Unavailable what="Headline search"/> : !data.items.length ? <p className="b5-empty">No saved headline contains “{query}”.</p> :
        <ul className="b5-list">{data.items.map(item => { const href = safeHttpUrl(item.url); const title = highlightParts(item.title, query).map((part, i) => part.match ? <mark key={i}>{part.text}</mark> : <span key={i}>{part.text}</span>);
          return <li key={item.id}><Open symbol={item.symbol} onCompany={onCompany}/> {href ? <a href={href} target="_blank" rel="noreferrer">{title}</a> : <span>{title}</span>}<small>{item.source} · {savedDateLabel(item.published_at, timezone)}</small></li>; })}
          {data.has_more && <li><small>Showing the newest {data.items.length}. Add words to narrow the search.</small></li>}</ul>}
  </section>;
}

function Filings({ timezone, onCompany }: { timezone: string; onCompany?: (s: string) => void }) {
  const [form, setForm] = useState<string | null>(null);
  const [limit, setLimit] = useState(30);
  const { data, loading } = useFolioJson<{ items: (Headline & { form: string })[]; forms: { form: string; count: number }[] }>('/api/b5/filings?days=90');
  const shown = (data?.items ?? []).filter(item => !form || item.form === form);
  return <section className="panel b5-panel" aria-labelledby="b5-filings">
    <h2 id="b5-filings">Saved SEC filings by form · 90 days</h2>
    {loading ? <Loading/> : !data ? <Unavailable what="Saved filings"/> : !data.items.length ? <p className="b5-empty">No saved SEC filings in the last 90 days.</p> : <>
      <div className="b5-chips" role="group" aria-label="Filter by form">
        <button type="button" className="button secondary" aria-pressed={form === null} onClick={() => { setForm(null); setLimit(30); }}>All ({data.items.length})</button>
        {data.forms.map(f => <button type="button" key={f.form} className="button secondary" aria-pressed={form === f.form} onClick={() => { setForm(f.form); setLimit(30); }}>{f.form} ({f.count})</button>)}
      </div>
      <ul className="b5-list">{shown.slice(0, limit).map(item => { const href = safeHttpUrl(item.url); return <li key={item.id}><Open symbol={item.symbol} onCompany={onCompany}/> {href ? <a href={href} target="_blank" rel="noreferrer">Form {item.form}</a> : <span>Form {item.form}</span>}<small>{savedDateLabel(item.published_at, timezone)}</small></li>; })}</ul>
      {shown.length > limit && <button type="button" className="text-button" onClick={() => setLimit(n => n + 30)}>Show more ({shown.length - limit} left)</button>}
    </>}
  </section>;
}

type RunDiff = { older: { created_at: string }; newer: { created_at: string }; kept_sources: number;
  added_sources: { id: string; title: string; source: string; url: string }[]; removed_sources: { id: string; title: string; source: string; url: string }[];
  observations: { added: string[]; removed: string[] }; gaps: { added: string[]; removed: string[] } };

function ReportDiff({ timezone }: { timezone: string }) {
  const { data, loading } = useFolioJson<{ runs: { id: string; schedule_id: string; created_at: string; title: string; evidence_count: number }[] }>('/api/b5/report-runs?limit=60');
  const [a, setA] = useState(''), [b, setB] = useState('');
  const runs = data?.runs ?? [];
  const pair = a && b && a !== b ? `/api/b5/report-diff?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}` : null;
  const diff = useFolioJson<RunDiff>(pair);
  const label = (r: typeof runs[number]) => `${r.title} · ${savedDateLabel(r.created_at, timezone)} · ${r.evidence_count} sources`;
  const sources = (title: string, list: RunDiff['added_sources']) => <div><h3>{title} ({list.length})</h3>{list.length ? <ul className="b5-list">{list.slice(0, 40).map(s => { const href = safeHttpUrl(s.url); return <li key={s.id}>{href ? <a href={href} target="_blank" rel="noreferrer">{s.title || s.id}</a> : <span>{s.title || s.id}</span>}<small>{s.source}</small></li>; })}</ul> : <p className="b5-empty">None.</p>}</div>;
  const lines = (title: string, change: { added: string[]; removed: string[] }) => <div><h3>{title}</h3>{!change.added.length && !change.removed.length ? <p className="b5-empty">No change.</p> :
    <ul className="b5-list">{change.added.map(x => <li key={'+' + x}><b>Added</b> {x}</li>)}{change.removed.map(x => <li key={'-' + x}><b>Removed</b> {x}</li>)}</ul>}</div>;
  return <section className="panel b5-panel" aria-labelledby="b5-diff">
    <h2 id="b5-diff">Compare two saved reports</h2>
    <p>What changed between two saved report runs: sources added or dropped, and observation or gap lines that differ. A changed source list does not mean the underlying events changed.</p>
    {loading ? <Loading/> : !data ? <Unavailable what="Saved reports"/> : runs.length < 2 ? <p className="b5-empty">At least two saved reports are needed to compare.</p> : <>
      <div className="b5-row">
        <label>First report <select value={a} onChange={event => setA(event.target.value)}><option value="">Choose…</option>{runs.map(r => <option key={r.id} value={r.id}>{label(r)}</option>)}</select></label>
        <label>Second report <select value={b} onChange={event => setB(event.target.value)}><option value="">Choose…</option>{runs.map(r => <option key={r.id} value={r.id} disabled={r.id === a}>{label(r)}</option>)}</select></label>
      </div>
      {!pair ? <p className="b5-empty">Choose two different reports.</p> : diff.loading ? <Loading/> : !diff.data ? <Unavailable what="This comparison"/> : <div className="b5-diff">
        <p>From {savedDateLabel(diff.data.older.created_at, timezone)} to {savedDateLabel(diff.data.newer.created_at, timezone)} · {diff.data.kept_sources} sources in both.</p>
        {sources('Sources added', diff.data.added_sources)}{sources('Sources no longer listed', diff.data.removed_sources)}
        {lines('Observations', diff.data.observations)}{lines('Gaps', diff.data.gaps)}
      </div>}
    </>}
  </section>;
}

function UntrackedTickers() {
  const { data, loading } = useFolioJson<{ days: number; tickers: { symbol: string; count: number; example: string; example_url: string }[] }>('/api/b5/untracked-tickers?days=14');
  const [added, setAdded] = useState<Record<string, string>>({});
  async function add(symbol: string) {
    setAdded(s => ({ ...s, [symbol]: 'Adding…' }));
    try { // the CSV import never changes a ticker that is already saved (this list may be out of date)
      const r = await request<{ applied: number; skipped: { reason: string }[] }>('/api/import/watchlist-csv', { csv: `symbol\n${symbol}`, dry_run: false });
      setAdded(s => ({ ...s, [symbol]: r.applied ? 'Added as unverified. Confirm the company in Watchlist.' : `Not added: ${r.skipped[0]?.reason ?? 'nothing to add'}.` })); }
    catch (error) { setAdded(s => ({ ...s, [symbol]: (error as Error).message })); }
  }
  return <section className="panel b5-panel" aria-labelledby="b5-untracked">
    <h2 id="b5-untracked">Tickers in saved news you do not track</h2>
    <p>Explicit tickers ($ABC or “NYSE: ABC”) in saved headlines and excerpts from the last 14 days that are not in your company list. A mention is not a reason to follow a company.</p>
    {loading ? <Loading/> : !data ? <Unavailable what="Ticker mentions"/> : !data.tickers.length ? <p className="b5-empty">No untracked explicit tickers in saved news from the last 14 days.</p> :
      <ul className="b5-list">{data.tickers.map(t => { const href = safeHttpUrl(t.example_url); return <li key={t.symbol}>
        <strong className="b5-symbol">{t.symbol}</strong> <span>{t.count} saved {t.count === 1 ? 'item' : 'items'}</span>
        <small>e.g. {href ? <a href={href} target="_blank" rel="noreferrer">{t.example}</a> : t.example}</small>
        {added[t.symbol] ? <small role="status">{added[t.symbol]}</small> : <button type="button" className="text-button" onClick={() => void add(t.symbol)}>Add to watchlist as unverified</button>}
      </li>; })}</ul>}
  </section>;
}

function NotesTools({ onCompany }: { onCompany?: (s: string) => void }) {
  const coverage = useFolioJson<{ watched: number; missing: { symbol: string; name: string; held: boolean }[] }>('/api/b5/notes-coverage');
  const [status, setStatus] = useState('');
  async function exportMarkdown() {
    setStatus('Preparing…');
    try {
      const [notes, diary] = await Promise.all([request<{ notes: { symbol: string; note: string; tags: string[]; updated_at: string }[] }>('/api/notes'), request<{ entries: { symbol: string; body: string; created_at: string }[] }>('/api/b5/diary')]);
      const now = new Date();
      downloadFile(`folio-notes-${calendarDateKey(now)}.md`, notesMarkdown(notes.notes, diary.entries, now), 'text/markdown;charset=utf-8');
      setStatus(`Exported ${notes.notes.length} notes and ${diary.entries.length} diary entries.`);
    } catch (error) { setStatus((error as Error).message); }
  }
  const missing = coverage.data?.missing ?? [];
  return <section className="panel b5-panel" aria-labelledby="b5-notes">
    <h2 id="b5-notes">Notes and diary</h2>
    <div className="b5-row"><button type="button" className="button secondary" onClick={() => void exportMarkdown()}>Export notes and diary as Markdown</button>{status && <small role="status">{status}</small>}</div>
    <h3>Companies without a saved note</h3>
    {coverage.loading ? <Loading/> : !coverage.data ? <Unavailable what="Note coverage"/> : !coverage.data.watched ? <p className="b5-empty">No confirmed companies are being watched.</p>
      : !missing.length ? <p className="b5-empty">Every watched company ({coverage.data.watched}) has a saved note.</p> : <>
        <p>{missing.length} of {coverage.data.watched} watched companies have no saved note. Holdings are listed first.</p>
        <div className="b5-chips">{missing.map(m => <span key={m.symbol} title={m.name}><Open symbol={m.symbol} onCompany={onCompany}/>{m.held && <small> held</small>}</span>)}</div>
      </>}
  </section>;
}

function Groups({ onCompany }: { onCompany?: (s: string) => void }) {
  const { data, loading } = useFolioJson<{ groups: { name: string; symbols: string[] }[]; ungrouped: string[] }>('/api/b5/groups');
  return <section className="panel b5-panel" aria-labelledby="b5-groups">
    <h2 id="b5-groups">Watchlist groups</h2>
    {loading ? <Loading/> : !data ? <Unavailable what="Watchlist groups"/> : !data.groups.length && !data.ungrouped.length ? <p className="b5-empty">No companies are being watched.</p> : <>
      {!data.groups.length && <p className="b5-empty">No groups yet. Add a group when editing a company.</p>}
      <ul className="b5-list">{data.groups.map(g => <li key={g.name}><strong>{g.name}</strong> <small>{g.symbols.length}</small><div className="b5-chips">{g.symbols.map(s => <Open key={s} symbol={s} onCompany={onCompany}/>)}</div></li>)}
        {data.ungrouped.length > 0 && <li><strong>In no group</strong> <small>{data.ungrouped.length}</small><div className="b5-chips">{data.ungrouped.map(s => <Open key={s} symbol={s} onCompany={onCompany}/>)}</div></li>}</ul>
    </>}
  </section>;
}

function UiPreferences() {
  const [status, setStatus] = useState('');
  function save() {
    try { const out = exportUiPrefs(localStorage); downloadFile('folio-display-preferences.json', out.file, 'application/json'); setStatus(out.count ? `Saved ${out.count} display choices.` : 'No display choices are set in this browser yet; the file is empty.'); }
    catch { setStatus('This browser does not allow reading its saved choices.'); }
  }
  async function load(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]; event.target.value = '';
    if (!file) return;
    const parsed = parseUiPrefs(await file.text());
    if ('error' in parsed) { setStatus(parsed.error); return; }
    try { for (const [key, value] of Object.entries(parsed.items)) localStorage.setItem(key, value); setStatus(`Restored ${Object.keys(parsed.items).length} display choices. Reload Folio to apply them.`); }
    catch { setStatus('This browser did not allow saving the choices.'); }
  }
  return <section className="panel b5-panel" aria-labelledby="b5-prefs">
    <h2 id="b5-prefs">Display preferences file</h2>
    <p>Theme, sort orders, filters and layout choices kept in this browser. Holdings, notes and other records are not included.</p>
    <div className="b5-row"><button type="button" className="button secondary" onClick={save}>Save preferences to a file</button>
      <label className="button secondary b5-file">Load preferences file<input type="file" accept="application/json,.json" onChange={event => void load(event)}/></label></div>
    {status && <p role="status">{status}</p>}
  </section>;
}

/** Batch 5 research hub: read-only views over saved news, filings, reports, notes and groups. */
export default function B5Research({ timezone = 'America/New_York', onCompany }: { timezone?: string; onCompany?: (symbol: string) => void }) {
  return <div className="b5-hub">
    <NewsActivity timezone={timezone} onCompany={onCompany}/>
    <HeadlineSearch timezone={timezone} onCompany={onCompany}/>
    <NewsHours timezone={timezone}/>
    <Filings timezone={timezone} onCompany={onCompany}/>
    <UntrackedTickers/>
    <ReportDiff timezone={timezone}/>
    <NotesTools onCompany={onCompany}/>
    <Groups onCompany={onCompany}/>
    <UiPreferences/>
  </div>;
}
