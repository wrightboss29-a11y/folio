import { useEffect, useMemo, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { ExternalLink, FileText, Search, Sparkles } from 'lucide-react';
import type { EventItem, Instrument } from './types';
import './insider-activity.css';

type Filing = EventItem & { transactions: string[]; period: string; owners: string; structured: boolean; omitted: number };

function safeSecUrl(value: string) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && (url.hostname === 'www.sec.gov' || url.hostname.endsWith('.sec.gov')) ? value : undefined;
  } catch { return undefined; }
}

function parsedFiling(item: EventItem): Filing {
  const lines = (item.summary || '').split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  const structured = lines[0]?.startsWith('SEC Form 4 structured transaction details (as reported):') || false;
  return {
    ...item,
    structured,
    transactions: structured ? lines.filter(line => /^\d+\.\s/.test(line)) : [],
    period: structured ? lines.find(line => line.startsWith('Report period:'))?.replace(/^Report period:\s*/, '') || '' : '',
    owners: structured ? lines.find(line => /^Reporting owners?:/.test(line)) || '' : '',
    // The saved excerpt lists at most 8 rows per filing and says so in a "Showing N of M" line.
    omitted: structured ? Math.max(0, Number(lines.find(line => /^Showing \d+ of \d+ structured/.test(line))?.match(/of (\d+)/)?.[1] || 0) - lines.filter(line => /^\d+\.\s/.test(line)).length) : 0,
  };
}

const PAGE_SIZE = 20;
function transactionCode(line: string) { return line.match(/\bcode\s+([A-Z])\b/i)?.[1]?.toUpperCase() || ''; }
function shortDate(value: string) {
  const parsed = new Date(value);
  return Number.isNaN(parsed.valueOf()) ? 'Date unavailable' : parsed.toLocaleString('en-US', { month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' });
}

function InsiderActivity({ news, instruments, aiEnabled, busy, onAnalyze }: {
  news: EventItem[];
  instruments: Instrument[];
  aiEnabled: boolean;
  busy: boolean;
  onAnalyze: (id: string) => void;
}) {
  const [query, setQuery] = useState('');
  const [windowDays, setWindowDays] = useState(30);
  const [activity, setActivity] = useState<'all' | 'open-market'>('all');
  const [shown, setShown] = useState(PAGE_SIZE);
  useEffect(() => setShown(PAGE_SIZE), [query, windowDays, activity]);
  const verified = useMemo(() => new Map(instruments.filter(item => item.verified && item.status === 'watching').map(item => [item.symbol, item])), [instruments]);
  const allFilings = useMemo(() => news
    .filter(item => item.kind === 'filing' && /\bfiled\s+4(?:\/A)?\b/i.test(item.title) && item.source === 'SEC EDGAR' && verified.has(item.symbol))
    .map(parsedFiling)
    .sort((a, b) => b.published_at.localeCompare(a.published_at)), [news, verified]);
  const cutoff = windowDays ? Date.now() - windowDays * 86400000 : 0;
  const current = allFilings.filter(item => !cutoff || Date.parse(item.published_at) >= cutoff);
  const term = query.trim().toLocaleLowerCase();
  const filtered = current.filter(item => {
    const instrument = verified.get(item.symbol);
    if (term && !`${item.symbol} ${instrument?.name || ''} ${item.title} ${item.owners} ${item.transactions.join(' ')}`.toLocaleLowerCase().includes(term)) return false;
    return activity !== 'open-market' || item.transactions.some(line => ['P', 'S'].includes(transactionCode(line)));
  });
  const rows = current.flatMap(item => item.transactions.map(line => ({ filing: item, line, code: transactionCode(line) })));
  const purchases = rows.filter(row => row.code === 'P').length;
  const sales = rows.filter(row => row.code === 'S').length;
  const awards = rows.filter(row => row.code === 'A').length;
  const dateLabel = windowDays ? `Last ${windowDays} days` : 'All saved';
  const unparsed = current.filter(item => !item.structured).length, omittedRows = current.reduce((sum, item) => sum + item.omitted, 0);

  return <div className="insider-activity">
    <section className="panel insider-hero">
      <div className="insider-hero-mark"><FileText size={20}/></div>
      <div><div className="eyebrow">SEC OWNERSHIP FILINGS · {dateLabel.toUpperCase()}</div><h2>Insider and ownership activity</h2><p>Structured Form 4 rows from recent SEC filings for your verified watchlist. Filing codes and footnotes matter; reported transactions do not establish intent or explain a stock move.</p></div>
    </section>

    <div className="insider-summary">
      <article className="panel"><span>Form 4 filings</span><strong>{current.length}</strong><small>Recent SEC records</small></article>
      <article className="panel"><span>Code P rows</span><strong>{purchases}</strong><small>Open-market or private purchase</small></article>
      <article className="panel"><span>Code S rows</span><strong>{sales}</strong><small>Open-market or private sale</small></article>
      <article className="panel"><span>Code A rows</span><strong>{awards}</strong><small>Grant, award, or other acquisition</small></article>
    </div>
    {(unparsed > 0 || omittedRows > 0) && <p className="form-note" role="note">Row counts cover saved transaction rows only: {unparsed > 0 ? `${unparsed} of ${current.length} filings have no structured rows saved` : ''}{unparsed > 0 && omittedRows > 0 ? ' and ' : ''}{omittedRows > 0 ? `${omittedRows} row${omittedRows === 1 ? '' : 's'} beyond the first 8 of a filing ${omittedRows === 1 ? 'is' : 'are'} not counted` : ''}. Open a filing for its full list.</p>}

    <section className="panel insider-list">
      <header className="insider-list-head"><div><h3>SEC Form 4 filings <span>{filtered.length}</span></h3><p>Transaction rows are issuer-reported. Open the filing for footnotes, ownership detail, and amendments.</p></div><label>Window<select aria-label="Form 4 date window" value={windowDays} onChange={event => setWindowDays(Number(event.target.value))}><option value={7}>7 days</option><option value={30}>30 days</option><option value={90}>90 days</option><option value={365}>1 year</option><option value={0}>All saved</option></select></label></header>
      <div className="insider-filters">
        <div className="insider-search"><Search size={14}/><input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Search ticker, company, owner" aria-label="Search insider filings"/></div>
        <div className="filter-tabs" role="group" aria-label="Insider transaction type"><button type="button" aria-pressed={activity === 'all'} className={activity === 'all' ? 'active' : ''} onClick={() => setActivity('all')}>All Form 4</button><button type="button" aria-pressed={activity === 'open-market'} className={activity === 'open-market' ? 'active' : ''} onClick={() => setActivity('open-market')}>Code P / S only</button></div>
      </div>
      {filtered.length ? <div className="insider-filings">{filtered.slice(0, shown).map(item => {
        const instrument = verified.get(item.symbol);
        const filingUrl = safeSecUrl(item.url);
        return <article className="insider-filing" key={item.id}>
          <div className="insider-filing-top"><div><span className="insider-symbol">{item.symbol}</span><span className="insider-company">{instrument?.name || item.symbol}</span></div><time>{shortDate(item.published_at)}</time></div>
          <h4>{item.title}{/\/A\b/i.test(item.title) && <span className="insider-amendment">Amendment</span>}</h4>
          {item.structured ? <>
            {item.period && <p className="insider-period">Report period: {item.period}</p>}
            {item.owners && <p className="insider-owner">{item.owners}</p>}
            {item.transactions.length ? <ul>{item.transactions.map((line, index) => <li key={`${item.id}:${index}`}><span className={`insider-code ${['P', 'S'].includes(transactionCode(line)) ? 'open-market' : ''}`}>{transactionCode(line) || 'ROW'}</span><span>{line.replace(/^\d+\.\s*/, '')}</span></li>)}</ul> : <p className="insider-muted">Structured transaction rows were not included in this saved summary.</p>}
            <small className="insider-caveat">Rows are limited to the saved structured excerpt. Verify the complete filing, footnotes, and any later amendment.</small>
          </> : <p className="insider-muted">Form 4 filing saved. Structured details are not available in this record yet; open the SEC filing for the reported transactions.</p>}
          <div className="insider-actions">{filingUrl && <a href={filingUrl} target="_blank" rel="noreferrer">Open SEC filing <ExternalLink size={12}/></a>}<button type="button" disabled={busy || !aiEnabled} title={!aiEnabled ? 'Enable local AI in Reports → AI & connections first' : undefined} onClick={() => onAnalyze(item.id)}><Sparkles size={13}/>Queue AI source review</button></div>
        </article>;
      })}{filtered.length > shown && <div className="insider-more"><p role="status">Showing {shown} of {filtered.length} filings.</p><button type="button" className="button secondary" onClick={() => setShown(count => count + PAGE_SIZE)}>Show {Math.min(PAGE_SIZE, filtered.length - shown)} more</button></div>}</div> : <div className="insider-empty"><FileText size={22}/><h4>{allFilings.length ? 'No filings match these filters' : 'No recent Form 4 filings saved'}</h4><p>{allFilings.length ? 'Try a longer window, clear the search, or show all Form 4 rows.' : 'Folio adds Form 4 filings as SEC company monitoring refreshes. This view only includes verified names in your active watchlist.'}</p></div>}
    </section>
  </div>;
}
export default withPanelBoundary(InsiderActivity, 'Insider activity');
