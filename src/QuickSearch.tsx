import { useEffect, useMemo, useState, type KeyboardEvent, type ReactNode } from 'react';
import { ArrowRight, Clock3, Search, Trash2 } from 'lucide-react';
import type { Instrument } from './types';
import { matchActions, normalizeSearch as normalize } from './quickActionsLogic';
import './quick-search.css';

type SearchKind = 'company' | 'section' | 'action';
type RecentSearch = { kind: 'company' | 'section'; id: string };
export type QuickAction = { id: string; title: string; detail: string; keywords?: string; run: () => void };
type Result = { id: string; kind: SearchKind; title: string; detail: string; run: () => void };
type Scope = 'all' | SearchKind | 'recent';

const RECENT_KEY = 'folio-quick-search-recent-v1';
const MAX_RECENT = 8;

function readRecent(): RecentSearch[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(RECENT_KEY) || '[]');
    if (!Array.isArray(value)) return [];
    const unique = new Map<string, RecentSearch>();
    for (const row of value) {
      if (!row || (row.kind !== 'company' && row.kind !== 'section') || typeof row.id !== 'string' || !row.id.trim() || row.id.length > 100) continue;
      const entry = { kind: row.kind as RecentSearch['kind'], id: row.id.trim() };
      unique.set(`${entry.kind}:${entry.id}`, entry);
    }
    return [...unique.values()].slice(0, MAX_RECENT);
  } catch {
    return [];
  }
}

export default function QuickSearch({ instruments, sections, actions = [], pinned = [], onCompany, onSection, everything }: {
  instruments: Instrument[];
  /** Optional second tab, "Everything": the service-wide search. Without it no tab row is shown. */
  everything?: ReactNode;
  sections: readonly string[];
  actions?: readonly QuickAction[];
  /** The user's pinned symbols: offered first when nothing is typed. */
  pinned?: readonly string[];
  onCompany: (symbol: string) => void;
  onSection: (section: string) => void;
}) {
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const [scope, setScope] = useState<Scope>('all');
  const [recent, setRecent] = useState<RecentSearch[]>(readRecent);
  const [status, setStatus] = useState('');
  const [panel, setPanel] = useState<'quick' | 'everything'>('quick');

  const groups = useMemo(() => {
    const term = normalize(query.trim());
    const companyItems = instruments.filter(item => item.status === 'watching')
      .map(item => ({ id: item.symbol, kind: 'company' as const, title: item.symbol, detail: `${item.name}${item.verified ? '' : ' · identity unconfirmed'} · ${item.groups.join(', ')}`, run: () => onCompany(item.symbol) }))
      .filter(item => !term || normalize(`${item.title} ${item.detail}`).includes(term))
      .sort((a, b) => Number(normalize(b.title) === term) - Number(normalize(a.title) === term) || Number(normalize(b.title).startsWith(term)) - Number(normalize(a.title).startsWith(term)) || a.title.localeCompare(b.title));
    const pageItems = sections.map(section => ({ id: section, kind: 'section' as const, title: section, detail: 'Open section', run: () => onSection(section) }))
      .filter(item => !term || normalize(item.title).includes(term));
    const actionItems = matchActions(actions, term).map(action => ({ id: action.id, kind: 'action' as const, title: action.title, detail: action.detail, run: action.run }));
    const companyBySymbol = new Map(companyItems.map(item => [item.id, item]));
    const sectionByName = new Map(pageItems.map(item => [item.id, item]));
    const recentItems = recent.flatMap(item => {
      const result = item.kind === 'company' ? companyBySymbol.get(item.id) : sectionByName.get(item.id);
      return result ? [{ ...result, detail: `Recent · ${result.detail}` }] : [];
    });
    const pinnedItems = pinned.flatMap(symbol => { const result = companyBySymbol.get(symbol); return result ? [{ ...result, detail: `Pinned · ${result.detail}` }] : []; });
    const pinnedIds = new Set(pinnedItems.map(item => item.id));
    const recentIds = new Set(recentItems.map(item => `${item.kind}:${item.id}`));
    const allItems = term
      ? [...companyItems.slice(0, 12), ...pageItems, ...actionItems]
      : [...pinnedItems, ...recentItems.filter(item => item.kind !== 'company' || !pinnedIds.has(item.id)), ...pageItems.filter(item => !recentIds.has(`${item.kind}:${item.id}`)), ...actionItems];
    return { companyItems, pageItems, recentItems, actionItems, allItems };
  }, [instruments, sections, actions, pinned, query, recent, onCompany, onSection]);

  const results = scope === 'company' ? groups.companyItems.slice(0, 24)
    : scope === 'section' ? groups.pageItems
      : scope === 'action' ? groups.actionItems
        : scope === 'recent' ? groups.recentItems
          : groups.allItems;
  const current = Math.min(active, Math.max(0, results.length - 1));

  function choose(item: Result) {
    if (item.kind === 'action') { setStatus(`Running ${item.title}.`); item.run(); return; } // actions are not kept in recent searches
    const entry = { kind: item.kind, id: item.id };
    const next = [{ ...entry }, ...recent.filter(old => old.kind !== entry.kind || old.id !== entry.id)].slice(0, MAX_RECENT);
    setRecent(next);
    setStatus(`${item.kind === 'company' ? 'Opening' : 'Opening'} ${item.title}.`);
    try { localStorage.setItem(RECENT_KEY, JSON.stringify(next)); }
    catch { setStatus(`${item.title} opened. Recent searches could not be saved in this browser.`); }
    item.run();
  }

  function clearRecent() {
    setRecent([]);
    try { localStorage.removeItem(RECENT_KEY); setStatus('Recent searches cleared.'); }
    catch { setStatus('Recent searches cleared for this session. Browser storage is unavailable.'); }
    setActive(0);
  }

  const tabs: { value: Scope; label: string; count: number }[] = [
    { value: 'all', label: 'All', count: groups.allItems.length },
    { value: 'company', label: 'Companies', count: groups.companyItems.length },
    { value: 'section', label: 'Sections', count: groups.pageItems.length },
    ...(actions.length ? [{ value: 'action' as const, label: 'Actions', count: groups.actionItems.length }] : []),
    { value: 'recent', label: 'Recent', count: groups.recentItems.length },
  ];
  const listId = 'quick-search-results';
  // Keep the arrow-key selection visible inside the scrolling list.
  useEffect(() => { document.getElementById(`${listId}-${current}`)?.scrollIntoView({ block: 'nearest' }); }, [current, results.length]);

  const panels = [{ value: 'quick', label: 'Companies and sections' }, { value: 'everything', label: 'Everything' }] as const;
  function tabKey(event: KeyboardEvent<HTMLButtonElement>) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const next = event.key === 'Home' ? 'quick' : event.key === 'End' ? 'everything' : panel === 'quick' ? 'everything' : 'quick'; // two tabs: left and right both switch
    setPanel(next);
    document.getElementById(`quick-search-tab-${next}`)?.focus();
  }

  return <div className="quick-search">
    {everything && <div className="r6-tabs" role="tablist" aria-label="Search mode">
      {panels.map(tab => <button key={tab.value} id={`quick-search-tab-${tab.value}`} type="button" role="tab" aria-selected={panel === tab.value} aria-controls={`quick-search-panel-${tab.value}`} tabIndex={panel === tab.value ? 0 : -1} className={panel === tab.value ? 'selected' : ''} onClick={() => setPanel(tab.value)} onKeyDown={tabKey}>{tab.label}</button>)}
    </div>}
    <div id="quick-search-panel-quick" role={everything ? 'tabpanel' : undefined} aria-labelledby={everything ? 'quick-search-tab-quick' : undefined} hidden={panel !== 'quick'}>
    <div className="quick-search-field"><Search size={18}/><input data-quick-search autoComplete="off" type="search" role="combobox" aria-label="Search companies, sections and actions" aria-autocomplete="list" aria-expanded={results.length > 0} aria-controls={listId} aria-activedescendant={results.length ? `${listId}-${current}` : undefined} placeholder="Search a ticker, company, section, or action" value={query} onChange={event => { setQuery(event.target.value); setActive(0); setStatus(''); }} onKeyDown={event => {
      if (event.key === 'ArrowDown' && results.length) { event.preventDefault(); setActive((current + 1) % results.length); }
      else if (event.key === 'ArrowUp' && results.length) { event.preventDefault(); setActive((current + results.length - 1) % results.length); }
      else if (event.key === 'Home' && results.length) { event.preventDefault(); setActive(0); }
      else if (event.key === 'End' && results.length) { event.preventDefault(); setActive(results.length - 1); }
      else if (event.key === 'Enter' && results[current]) { event.preventDefault(); choose(results[current]); }
      else if (event.key === 'Escape' && query) { event.preventDefault(); event.stopPropagation(); setQuery(''); setActive(0); setStatus('Search cleared. Press Escape again to close.'); }
    }}/></div>
    <div className="quick-search-toolbar" role="group" aria-label="Filter search results">
      {tabs.map(tab => <button key={tab.value} type="button" aria-pressed={scope === tab.value} className={scope === tab.value ? 'selected' : ''} onClick={() => { setScope(tab.value); setActive(0); }}>
        {tab.value === 'recent' && <Clock3 size={13}/>} {tab.label}<span>{tab.count}</span>
      </button>)}
      {recent.length > 0 && <button type="button" className="quick-search-clear" onClick={clearRecent}><Trash2 size={13}/> Clear recent</button>}
    </div>
    <p className="quick-search-hint">Use ↑ ↓ to move, Home or End to jump, and Enter to open. Recent companies and sections stay on this device only.</p>
    <div id={listId} className="quick-search-results" role="listbox" aria-label="Search results" aria-busy={false}>
      {results.length ? results.map((item, index) => <button id={`${listId}-${index}`} key={`${item.kind}:${item.id}`} type="button" role="option" aria-selected={index === current} className={index === current ? 'active' : ''} onMouseEnter={() => setActive(index)} onClick={() => choose(item)}>
        <span className="quick-search-result-copy"><strong>{item.title}</strong><small>{item.detail}</small></span><span className="quick-search-result-kind">{item.kind === 'company' ? 'Company' : item.kind === 'action' ? 'Action' : 'Section'}</span><ArrowRight size={15}/>
      </button>) : <p role="status">{scope === 'recent' ? 'No recent searches yet. Choose a company or section to save it here.' : 'No matching tracked company or section.'}</p>}
    </div>
    <p className="quick-search-status" role="status" aria-live="polite">{status}</p>
    </div>
    {everything && <div id="quick-search-panel-everything" role="tabpanel" aria-labelledby="quick-search-tab-everything" hidden={panel !== 'everything'}>{everything}</div>}
  </div>;
}
