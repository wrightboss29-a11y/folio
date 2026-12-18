import type { Instrument } from './types';
import { portfolioMovers, signedPoints, type PortfolioTotals } from './portfolioMoversLogic.ts';
import { signedMoney } from './portfolioTable';
import './portfolio-movers.css';

export default function PortfolioMovers({ instruments, portfolio, onCompany }: { instruments: Instrument[]; portfolio: PortfolioTotals; onCompany?: (symbol: string) => void }) {
  const view = portfolioMovers(instruments, portfolio);
  if (!view.rows.length && !view.unpriced) return null;
  return <section className="panel pm-panel" aria-labelledby="pm-title">
    <h2 id="pm-title">What moved your portfolio today</h2>
    <p className="pm-note">Each holding's dollar change since the previous close, largest first. "Pts" is that move as a share of the portfolio's value before it, at your current share counts.{view.unpriced ? ` ${view.unpriced} holding${view.unpriced === 1 ? ' has' : 's have'} no price change yet and ${view.unpriced === 1 ? 'is' : 'are'} left out, so pts are not shown.` : ''}{view.mixedSessions ? ` Some prices are older (oldest from ${view.mixedSessions}), so these moves are from different sessions and pts are not shown.` : ''}{!view.unpriced && !view.mixedSessions && view.totalPoints == null && view.rows.length ? ' Pts are not shown because some holdings have no previous close.' : ''}</p>
    {view.rows.length ? <div className="pm-scroll ux-scroll" tabIndex={0} role="region" aria-labelledby="pm-title"><table className="pm-table" aria-labelledby="pm-title"><thead><tr><th scope="col">Holding</th><th scope="col" className="pm-num">Change</th><th scope="col" className="pm-num">Pts</th></tr></thead>
      <tbody>{view.rows.map(r => <tr key={r.symbol}>
        <th scope="row">{onCompany ? <button type="button" className="pm-link" onClick={() => onCompany(r.symbol)}>{r.symbol}</button> : r.symbol}<span className="pm-name">{r.name}</span></th>
        <td className="pm-num">{signedMoney(r.change)}</td><td className="pm-num">{signedPoints(r.points)}</td></tr>)}</tbody>
      <tfoot><tr><th scope="row">Priced holdings</th><td className="pm-num">{signedMoney(view.total)}</td><td className="pm-num">{signedPoints(view.totalPoints)}</td></tr></tfoot></table></div>
      : <p className="pm-note">No holding has a price change for today yet.</p>}
  </section>;
}
