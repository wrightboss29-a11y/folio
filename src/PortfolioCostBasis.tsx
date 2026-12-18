import { useState } from 'react';
import { Wallet } from 'lucide-react';
import { withPanelBoundary } from './PanelBoundary';
import type { Instrument } from './types';
import { SortableTh } from './TableTools';
import type { SortDirection, SortState } from './tableSort';
import { signedMoney } from './portfolioTable';
import { costBasisRows, costBasisTotals, priceDatesNote, sortCostBasis, type CostBasisKey } from './costBasisLogic';
import './cost-basis.css';

const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 });
const money = (v: number | null) => v == null ? '—' : usd.format(v);
const pct = (v: number | null) => v == null ? '—' : `${v >= 0.005 ? '+' : v <= -0.005 ? '−' : ''}${Math.abs(v).toFixed(2)}%`;
const tone = (v: number | null) => v == null || Math.abs(v) < 0.005 ? undefined : v > 0 ? 'positive' : 'negative';

function PortfolioCostBasis({ instruments }: { instruments: Instrument[] }) {
  const [sort, setSort] = useState<SortState<CostBasisKey>>(null);
  const rows = costBasisRows(instruments);
  if (!rows.length) return null;
  const totals = costBasisTotals(rows), sorted = sortCostBasis(rows, sort);
  const unpriced = rows.length - (totals?.priced ?? 0);
  const th = (label: string, key: CostBasisKey, first: SortDirection = 'desc') => <SortableTh label={label} sortKey={key} sort={sort} onSort={setSort} first={first}/>;
  return <section className="panel cost-basis" aria-label="Cost basis">
    <div className="panel-heading"><div><h2><Wallet size={17}/> Cost basis</h2><p>What you paid for your shares compared with their saved prices. Totals count priced holdings only.</p></div></div>
    <div className="cost-basis-scroll ux-scroll" role="region" aria-label="Cost basis by holding, scrollable" tabIndex={0}>
      <table>
        <caption className="ux-sr-only">Cost, market value and unrealized gain or loss for each holding</caption>
        <thead><tr>{th('Holding', 'symbol', 'asc')}{th('Total cost', 'cost')}{th('Market value', 'value')}<th scope="col">Unrealized</th>{th('Unrealized %', 'unrealized_pct')}</tr></thead>
        <tbody>{sorted.map(r => <tr key={r.symbol}>
          <th scope="row">{r.symbol}<small>{r.quantity} × {money(r.cost / r.quantity)}</small></th>
          <td>{money(r.cost)}</td>
          <td>{r.value == null ? <span title="No saved price for this holding">— no price</span> : money(r.value)}</td>
          <td className={tone(r.unrealized)}>{signedMoney(r.unrealized)}</td>
          <td className={tone(r.unrealized_pct)}>{pct(r.unrealized_pct)}</td>
        </tr>)}</tbody>
        {totals && <tfoot><tr><th scope="row">Priced holdings ({totals.priced} of {totals.holdings})</th><td>{money(totals.cost)}</td><td>{money(totals.value)}</td><td className={tone(totals.unrealized)}>{signedMoney(totals.unrealized)}</td><td className={tone(totals.unrealized_pct)}>{pct(totals.unrealized_pct)}</td></tr></tfoot>}
      </table>
    </div>
    {unpriced > 0 && totals && <p className="cost-basis-note">{unpriced} holding{unpriced === 1 ? ' has' : 's have'} no saved price, so {unpriced === 1 ? 'it is' : 'they are'} left out of the totals.</p>}
    {priceDatesNote(rows) && <p className="cost-basis-note">{priceDatesNote(rows)}</p>}
    {!totals && <p className="cost-basis-note">No holding has a saved price yet, so value and gain or loss are not shown.</p>}
  </section>;
}
export default withPanelBoundary(PortfolioCostBasis, 'Cost basis');
