import { useMemo, useState } from 'react';
import { Download } from 'lucide-react';
import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { downloadText } from './chartExport';
import { COLUMNS, b5Csv, cellText, filterRows, fmtPct, readB5Prefs, saveB5Prefs, sortRows, tone } from './b5-market';
import type { B5Market as Market, B5Prefs, B5Vwap, SortKey } from './b5-market';
import './b5-market.css';

/** Trend, range and sector tables built only from saved daily and minute bars. Each panel says so when it has nothing to show. */
export default function B5Market({ onCompany }: { onCompany?: (symbol: string) => void }) {
  const { data, loading } = useFolioJson<Market>('/api/b5/market');
  const { data: vwap } = useFolioJson<B5Vwap>('/api/b5/vwap');
  const [prefs, setPrefs] = useState<B5Prefs>(() => readB5Prefs());
  const update = (next: Partial<B5Prefs>) => setPrefs(old => { const value = { ...old, ...next }; saveB5Prefs(value); return value; });
  const rows = useMemo(() => sortRows(filterRows(data?.rows ?? [], prefs.query), prefs.sort, prefs.dir), [data, prefs]);
  // Nothing while loading, and nothing for an older service without these routes.
  if (loading || !data || !Array.isArray(data.rows)) return null;
  const sortBy = (key: SortKey) => update(prefs.sort === key ? { dir: prefs.dir === 'asc' ? 'desc' : 'asc' } : { sort: key, dir: key === 'symbol' ? 'asc' : 'desc' });
  const mark = (key: SortKey) => prefs.sort === key ? <span aria-hidden="true">{prefs.dir === 'asc' ? ' ▲' : ' ▼'}</span> : null;
  const aria = (key: SortKey) => prefs.sort === key ? (prefs.dir === 'asc' ? 'ascending' : 'descending') : 'none';
  const name = (symbol: string) => onCompany ? <button type="button" className="b5-link" onClick={() => onCompany(symbol)}>{symbol}</button> : symbol;
  const sectors = (data.sectors ?? []).slice().sort((a, b) => (b.r21 ?? -Infinity) - (a.r21 ?? -Infinity) || a.symbol.localeCompare(b.symbol));
  const through = data.as_of ? `Saved daily bars through ${data.as_of}.` : 'No saved daily bars for watched companies yet.';

  return <div className="b5-market">
    <section className="panel b5-panel" aria-labelledby="b5-trend-title">
      <h2 id="b5-trend-title">Trend and range table</h2>
      <p className="b5-note">{through} {data.benchmark_date ? `Compared with ${data.benchmark} through ${data.benchmark_date}.` : `No saved ${data.benchmark} bars, so the comparison columns show “—”.`}</p>
      <MethodNote><p>Every figure uses saved daily bars as your price source adjusted them, counted in saved sessions. “vs SPY” is the company's return minus SPY's between the same two dates. Averages are simple averages of closes. The 52-week range uses the last 252 saved sessions' highs and lows. ATR is the simple average of 14 true ranges. Correlation and beta use daily returns over the last 60 saved sessions where both have bars. A figure without enough saved data shows “—”; nothing is filled in. These describe past prices only.</p></MethodNote>
      <div className="b5-controls">
        <label>Find company<input type="search" value={prefs.query} onChange={event => update({ query: event.target.value })} placeholder="Ticker or name"/></label>
        <button type="button" disabled={!rows.length} onClick={() => downloadText(b5Csv(rows, data.as_of), `folio-trend-table-${data.as_of || 'no-data'}.csv`)}><Download size={13}/> CSV</button>
      </div>
      {rows.length === 0 ? <p className="b5-note">{data.rows.length ? 'No watched company matches this search.' : 'No saved daily bars for watched companies yet.'}</p>
        : <div className="b5-scroll ux-scroll" tabIndex={0} role="region" aria-label="Trend and range table"><table className="b5-table">
          <thead><tr><th scope="col" aria-sort={aria('symbol')}><button type="button" onClick={() => sortBy('symbol')}>Company{mark('symbol')}</button></th>
            {COLUMNS.map(c => <th key={c.key} scope="col" className="b5-num" aria-sort={aria(c.key)} title={c.title}><button type="button" onClick={() => sortBy(c.key)}>{c.label}{mark(c.key)}</button></th>)}
            <th scope="col">Day</th></tr></thead>
          <tbody>{rows.map(r => <tr key={r.symbol}>
            <th scope="row">{name(r.symbol)}<span className="b5-sub">{r.date}</span></th>
            {COLUMNS.map(c => <td key={c.key} className="b5-num">{cellText(r, c.key)}</td>)}
            <td>{r.day_type === 'inside' ? 'Inside day' : r.day_type === 'outside' ? 'Outside day' : '—'}</td>
          </tr>)}</tbody></table></div>}
    </section>

    <section className="panel b5-panel" aria-labelledby="b5-sector-title">
      <h2 id="b5-sector-title">Sector fund returns</h2>
      <p className="b5-note">Saved daily closes of the 11 sector funds over 5, 21 and 63 saved sessions, ordered by the 21-session return.</p>
      {sectors.every(s => !s.date) ? <p className="b5-note">No saved daily bars for the sector funds yet.</p>
        : <div className="b5-scroll ux-scroll" tabIndex={0} role="region" aria-label="Sector fund returns"><table className="b5-table">
          <thead><tr><th scope="col">Fund</th><th scope="col" className="b5-num">5 sessions</th><th scope="col" className="b5-num">21 sessions</th><th scope="col" className="b5-num">63 sessions</th></tr></thead>
          <tbody>{sectors.map(s => <tr key={s.symbol}><th scope="row">{s.symbol}<span className="b5-sub">{s.sector}{s.date ? ` · ${s.date}` : ' · no saved bars'}</span></th>
            {([s.r5, s.r21, s.r63] as const).map((v, i) => <td key={i} className={`b5-num ${tone(v)}`}>{fmtPct(v)}</td>)}</tr>)}</tbody></table></div>}
    </section>

    <section className="panel b5-panel" aria-labelledby="b5-month-title">
      <h2 id="b5-month-title">Monthly returns</h2>
      <p className="b5-note">Last saved close of each month against the last saved close of the month before{data.months.length ? `; ${data.months.at(-1)} runs to the latest saved close` : ''}.</p>
      {!data.rows.length || !data.months.length ? <p className="b5-note">No saved daily bars for watched companies yet.</p>
        : <div className="b5-scroll ux-scroll" tabIndex={0} role="region" aria-label="Monthly returns"><table className="b5-table b5-heat">
          <thead><tr><th scope="col">Company</th>{data.months.map(m => <th key={m} scope="col" className="b5-num">{m}</th>)}</tr></thead>
          <tbody>{rows.map(r => <tr key={r.symbol}><th scope="row">{name(r.symbol)}</th>{data.months.map(m => <td key={m} className={`b5-num ${tone(r.monthly?.[m], 4)}`}>{fmtPct(r.monthly?.[m])}</td>)}</tr>)}</tbody></table></div>}
    </section>

    <section className="panel b5-panel" aria-labelledby="b5-gap-title">
      <h2 id="b5-gap-title">Opening gaps and fills</h2>
      <p className="b5-note">Opens at least 1% away from the previous saved close in the last 20 saved sessions, and the first session whose recorded range reached back to that close.</p>
      {!data.gaps.length ? <p className="b5-note">No opening gap of 1% or more in the last 20 saved sessions with a recorded open, high and low.</p>
        : <div className="b5-scroll ux-scroll" tabIndex={0} role="region" aria-label="Opening gaps"><table className="b5-table">
          <thead><tr><th scope="col">Company</th><th scope="col">Date</th><th scope="col" className="b5-num">Gap</th><th scope="col">Filled</th></tr></thead>
          <tbody>{data.gaps.slice(0, 40).map(g => <tr key={`${g.symbol}-${g.date}`}><th scope="row">{name(g.symbol)}</th><td>{g.date}</td><td className="b5-num">{fmtPct(g.gap_pct)}</td><td>{g.filled_on ? (g.filled_on === g.date ? 'Same session' : g.filled_on) : 'Not yet in saved bars'}</td></tr>)}</tbody></table></div>}
    </section>

    <section className="panel b5-panel" aria-labelledby="b5-cross-title">
      <h2 id="b5-cross-title">50- and 200-session average crossings</h2>
      <p className="b5-note">Where the 50-session average moved to the other side of the 200-session average in the last 20 saved sessions. A description of past prices only.</p>
      {!data.crosses.length ? <p className="b5-note">No crossing in the last 20 saved sessions, or fewer than 201 saved closes.</p>
        : <ul className="b5-list">{data.crosses.map(c => <li key={c.symbol}>{name(c.symbol)} · 50-session average crossed {c.direction} the 200-session average on {c.date}</li>)}</ul>}
    </section>

    <section className="panel b5-panel" aria-labelledby="b5-vwap-title">
      <h2 id="b5-vwap-title">Last price against session VWAP</h2>
      <p className="b5-note">Newest saved regular session (9:30–16:00 New York) of minute bars from the selected feed. VWAP here is (high + low + close) ÷ 3 weighted by minute volume: a bar estimate, not trade-by-trade.</p>
      {!vwap || !Array.isArray(vwap.rows) ? <p className="b5-note">Session VWAP is unavailable.</p>
        : !vwap.rows.length ? <p className="b5-note">No intraday data: no saved regular-session minute bars for watched companies on this feed.</p>
        : <div className="b5-scroll ux-scroll" tabIndex={0} role="region" aria-label="Last price against session VWAP"><table className="b5-table">
          <thead><tr><th scope="col">Company</th><th scope="col">Session</th><th scope="col" className="b5-num">Last</th><th scope="col" className="b5-num">VWAP</th><th scope="col" className="b5-num">vs VWAP</th></tr></thead>
          <tbody>{vwap.rows.map(v => <tr key={v.symbol}><th scope="row">{name(v.symbol)}<span className="b5-sub">{v.bars} bars</span></th><td>{v.session}</td><td className="b5-num">{v.last.toFixed(2)}</td><td className="b5-num">{v.vwap.toFixed(2)}</td><td className="b5-num">{fmtPct(v.vs_vwap_pct, 2)}</td></tr>)}</tbody></table></div>}
    </section>
  </div>;
}
