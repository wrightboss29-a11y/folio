import { lazy, Suspense, type ReactNode } from 'react';
import AnnualFundamentals from './AnnualFundamentals';
import CompanyAtAGlance from './CompanyAtAGlance';
import CompanyNewsPreview from './CompanyNewsPreview';
import TickerNote from './TickerNote';
import { safeHttpUrl } from './b5-research-logic';
import { dividendView } from './dividendCalendarLogic';
import { useFolioJson } from './useFolioJson';
import type { EventItem, Instrument, Snapshot } from './types';
import './company-page.css';

const Range52Week = lazy(() => import('./InsightPanels').then(m => ({ default: m.Range52Week })));
const ReturnsRow = lazy(() => import('./RoundThreePanels').then(m => ({ default: m.ReturnsRow })));
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
const show = (v: number | null | undefined, f: (n: number) => string) => typeof v === 'number' && Number.isFinite(v) ? f(v) : '—';

function Position({ instrument }: { instrument: Instrument }) {
  const p = instrument.position, m = instrument.metrics;
  if (!p) return <p className="cpg-empty">You have no holding entered for {instrument.symbol}.</p>;
  return <dl className="cpg-position">
    <div><dt>Shares</dt><dd>{p.quantity}</dd></div>
    <div><dt>Average cost</dt><dd>{usd.format(p.avg_cost)}</dd></div>
    <div><dt>Value</dt><dd>{show(m?.value, usd.format)}</dd></div>
    <div><dt>Unrealized</dt><dd>{show(m?.unrealized, usd.format)} ({show(m?.unrealized_pct, n => `${n.toFixed(1)}%`)})</dd></div>
  </dl>;
}

function Dividends({ symbol, held }: { symbol: string; held: boolean }) {
  const { data } = useFolioJson<unknown>('/api/dividend-calendar');
  const view = dividendView(data);
  const rows = view ? [...view.upcoming, ...view.recent].filter(r => r.symbol === symbol) : [];
  const splits = view ? view.splits.filter(s => s.symbol === symbol) : [];
  if (!rows.length && !splits.length) return <p className="cpg-empty">No dividend or split saved yet for {symbol}.{held ? '' : ' They load only for companies you hold.'}</p>;
  return <ul className="cpg-list">{rows.map(r => <li key={r.key}><strong>{r.dates}</strong><span>{r.amount}</span></li>)}{splits.map(s => <li key={s.key}><strong>{s.label}</strong><span>{s.text}</span></li>)}</ul>;
}

function Filings({ symbol, events }: { symbol: string; events: EventItem[] }) {
  const rows = events.filter(e => e.symbol === symbol && e.kind === 'filing').sort((a, b) => (b.published_at || '').localeCompare(a.published_at || '')).slice(0, 6);
  if (!rows.length) return <p className="cpg-empty">No SEC filing for {symbol} among the saved items shown here.</p>;
  return <ul className="cpg-list">{rows.map(e => <li key={e.id}>{safeHttpUrl(e.url) ? <a href={safeHttpUrl(e.url)} target="_blank" rel="noreferrer">{e.title}</a> : <strong>{e.title}</strong>}<span>{(e.published_at || '').slice(0, 10)}</span></li>)}</ul>;
}

/** Everything saved about one company on one page. The chart is passed in by App, which already loads its history. */
export default function CompanyPage({ data, symbol, chart, onSelect, onRead, onNews, onAlerts, onEvents, onAdd }: {
  data: Snapshot; symbol: string; chart: ReactNode; onSelect: (symbol: string) => void; onRead: (event: EventItem) => void;
  onNews: (symbol: string) => void; onAlerts: () => void; onEvents: () => void; onAdd: () => void;
}) {
  const instrument = data.instruments.find(i => i.symbol === symbol);
  if (!data.instruments.length) return <section className="panel cpg-panel"><p>Add a company to see its page.</p><button type="button" className="button primary" onClick={onAdd}>Add a company</button></section>;
  return <div className="cpg">
    <label className="cpg-pick">Company<select value={instrument ? symbol : ''} onChange={e => onSelect(e.target.value)}>
      {!instrument && <option value="">Choose a company</option>}
      {[...data.instruments].sort((a, b) => a.symbol.localeCompare(b.symbol)).map(i => <option key={i.symbol} value={i.symbol}>{i.symbol} · {i.name}</option>)}</select></label>
    {instrument && <Suspense fallback={null} key={symbol}>
      <section className="panel cpg-panel" aria-label={`${instrument.symbol} price`}>{chart}<ReturnsRow symbol={symbol}/><Range52Week symbol={symbol}/></section>
      <div className="cpg-grid">
        <section className="panel cpg-panel"><h2>Your position</h2><Position instrument={instrument}/><h2>Dividends and splits</h2><Dividends symbol={symbol} held={!!instrument.position}/></section>
        <section className="panel cpg-panel"><h2>Your note</h2><TickerNote symbol={symbol}/><h2>SEC filings</h2><Filings symbol={symbol} events={data.events}/></section>
        <section className="panel cpg-panel"><CompanyNewsPreview symbol={symbol} instrument={instrument} events={data.events} onRead={onRead} onOpenArchive={() => onNews(symbol)}/></section>
        <section className="panel cpg-panel"><CompanyAtAGlance instrument={instrument} events={data.events} alerts={data.alerts} rules={data.rules} timezone={data.settings.timezone} onOpenAlerts={onAlerts} onOpenEvents={onEvents}/></section>
      </div>
      <AnnualFundamentals symbol={symbol}/>
    </Suspense>}
  </div>;
}
