import { useEffect, useState } from 'react';
import { useFolioJson } from './useFolioJson';
import { downloadText } from './chartExport';
import { signedMoney } from './portfolioTable';
import { formatUsd } from './portfolioMoney';
import { SNAPSHOT_KEY, cashView, holdingChanges, holdingRows, holdingsCsv, isB5Portfolio, monthLeaders, readSnapshot, snapshotOf, type B5Portfolio as Data } from './b5-portfolio-logic';
import './b5-portfolio.css';

// Read the previous snapshot once per page load, before this load's snapshot replaces it (a remount or a strict-mode rerun reuses it).
let previous: ReturnType<typeof readSnapshot> | undefined;

/** Holdings changed since the previous visit, from a snapshot kept in this browser. */
function SinceLastVisit({ data }: { data: Data }) {
  const [changes, setChanges] = useState<{ since: number; lines: string[] } | null>(null);
  useEffect(() => {
    const current = snapshotOf(data, Date.now());
    try {
      if (previous === undefined) previous = readSnapshot(localStorage.getItem(SNAPSHOT_KEY));
      localStorage.setItem(SNAPSHOT_KEY, JSON.stringify(current));
    } catch { previous = null; /* storage off: nothing to compare */ }
    setChanges(previous ? { since: previous.at, lines: holdingChanges(previous, current) } : null);
  }, [data]);
  if (!changes) return <p className="b5p-note">Changes to your holdings will be listed here after your next visit.</p>;
  const when = new Date(changes.since).toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' });
  return <div><h3>Holdings changed since {when}</h3>
    {changes.lines.length ? <ul className="b5p-list">{changes.lines.map(l => <li key={l}>{l}</li>)}</ul> : <p className="b5p-note">No changes to shares or average cost.</p>}</div>;
}

export default function B5Portfolio() {
  const { data, loading } = useFolioJson<Data>('/api/portfolio/b5');
  if (loading) return null;
  if (!isB5Portfolio(data)) return null; // an older service: the hub stays hidden
  const t = data.totals, rows = holdingRows(data, Date.now()), leaders = monthLeaders(data), cash = cashView(data);
  if (!rows.length) return <section className="panel b5p" aria-labelledby="b5p-title"><h2 id="b5p-title">Holdings in detail</h2><p className="b5p-note">No holdings or recorded trades yet.</p></section>;
  return <section className="panel b5p" aria-labelledby="b5p-title">
    <div className="b5p-head"><h2 id="b5p-title">Holdings in detail</h2>
      <button type="button" className="button secondary" onClick={() => downloadText(holdingsCsv(data), 'folio-holdings-detail.csv')}>Download CSV</button></div>
    <dl className="b5p-figures">
      <div><dt>Unrealized (saved closes)</dt><dd>{signedMoney(t.unrealized)}</dd></div>
      <div><dt>Realized (recorded trades)</dt><dd>{signedMoney(t.realized)}</dd></div>
      <div><dt>Fees recorded</dt><dd>{t.fees ? formatUsd(t.fees) : '—'}</dd></div>
      <div><dt>Recorded cash</dt><dd>{cash ? cash.balance : '—'}</dd></div>
      <div><dt>Cash share of holdings + cash</dt><dd>{cash ? cash.share : '—'}</dd></div>
    </dl>
    {cash?.negative && <p className="b5p-note">Recorded cash is below zero: recorded withdrawals, fees and purchases exceed recorded deposits. Cash from before the ledger began is not known.</p>}
    <p className="b5p-note">{t.priced} of {t.held} holdings priced{t.newest_close ? ` · saved closes ${t.oldest_close === t.newest_close ? `as of ${t.newest_close}` : `from ${t.oldest_close} to ${t.newest_close}`}` : ''}.</p>
    {leaders && <p className="b5p-note">This month so far, at today’s share counts: largest change {leaders.best.symbol} {signedMoney(leaders.best.month_change)}{leaders.worst ? `, smallest ${leaders.worst.symbol} ${signedMoney(leaders.worst.month_change)}` : ''}.</p>}
    <div className="b5p-scroll ux-scroll" tabIndex={0} role="region" aria-label="Holdings in detail, scrollable">
      <table className="b5p-table">
        <thead><tr><th scope="col">Holding</th><th scope="col">Unrealized</th><th scope="col">Realized</th><th scope="col">Fees</th><th scope="col">Trades</th><th scope="col">Held in Folio since</th><th scope="col">Month so far</th>
          <th scope="col">Weight{data.drift.from ? ` ${data.drift.from} → ${data.drift.to}` : ''}</th><th scope="col">Close as of</th></tr></thead>
        <tbody>{rows.map(r => <tr key={r.symbol}><th scope="row">{r.symbol}</th><td>{r.unrealized}</td><td>{r.realized}</td><td>{r.fees}</td><td>{r.trades}</td><td>{r.since}</td><td>{r.month}</td><td>{r.drift}</td>
          <td className={r.stale ? 'b5p-stale' : undefined}>{r.asOf}{r.stale ? ' (behind)' : ''}</td></tr>)}</tbody>
      </table>
    </div>
    <p className="b5p-note">Weight change uses today’s share counts on both dates, so it shows how price moves alone shifted each holding’s share. {data.note}</p>
    <SinceLastVisit data={data}/>
  </section>;
}
