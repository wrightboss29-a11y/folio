import { useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { Download } from 'lucide-react';
import { request } from './api';
import type { Instrument } from './types';
import './holding-correlation.css';
import './ux.css';

type Pair = { value: number | null; observations: number; first_interval_from: string | null; last_interval_to: string | null };
type Matrix = { sessions: number; symbols: string[]; matrix: Pair[][]; latest_dates_aligned: boolean; as_of: string | null; note: string };

function HoldingCorrelation({ instruments }: { instruments: Instrument[] }) {
  const held = instruments.filter(item => item.verified && item.status === 'watching' && (item.position?.quantity ?? 0) > 0);
  const [chosen, setChosen] = useState<string[] | null>(null);
  const [sessions, setSessions] = useState(60);
  const [result, setResult] = useState<Matrix>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const symbols = (chosen ?? held.slice(0, 12).map(item => item.symbol))
    .filter(symbol => held.some(item => item.symbol === symbol));
  const matches = result && symbols.join(',') === result.symbols.join(',') && sessions === result.sessions;
  const uniquePairs = result && matches ? result.matrix.flatMap((row,i)=>row.flatMap((pair,j)=>j>i&&pair.value!=null?[pair]:[])) : [];
  const highlyAligned = uniquePairs.filter(pair=>pair.value!>=0.8).length;
  const inverselyAligned = uniquePairs.filter(pair=>pair.value!<=-0.3).length;

  async function refresh() {
    setBusy(true);
    setError('');
    setResult(undefined);
    try {
      const query = new URLSearchParams({ sessions: String(sessions), symbols: symbols.join(',') });
      setResult(await request<Matrix>(`/api/portfolio/correlation?${query}`));
    } catch {
      setError('Could not load holding correlations. Check that the monitor is running this Folio build.');
    } finally {
      setBusy(false);
    }
  }

  function exportCsv() {
    if(!result||!matches)return;
    const escape=(value:string)=>`"${value.replaceAll('"','""')}"`;
    const lines=[['Holding',...result.symbols].map(escape).join(',')];
    result.symbols.forEach((symbol,index)=>lines.push([symbol,...result.matrix[index].map(pair=>pair.value==null?'':`${pair.value.toFixed(4)} (${pair.observations}/${sessions})`)].map(escape).join(',')));
    const url=URL.createObjectURL(new Blob([lines.join('\r\n')],{type:'text/csv;charset=utf-8'}));
    const link=document.createElement('a');link.href=url;link.download=`folio-holding-correlations-${sessions}-sessions.csv`;link.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
  }

  return <details className="panel holding-correlation">
    <summary>Compare holding correlations</summary>
    <div>
      <p>Compare how daily closes moved together across your current holdings. Folio needs at least 20 matching return intervals per pair.</p>
      {held.length < 2 ? <p>Add at least two confirmed holdings to use this view.</p> : <>
        <fieldset disabled={busy}>
          <legend>Choose up to 12 holdings</legend>
          {held.map(({ symbol }) => <label key={symbol}><input type="checkbox"
            checked={symbols.includes(symbol)} disabled={symbols.length >= 12 && !symbols.includes(symbol)}
            onChange={event => setChosen(event.target.checked ? [...symbols, symbol] : symbols.filter(item => item !== symbol))}/>{symbol}</label>)}
          <label>Window <select value={sessions} onChange={event => setSessions(Number(event.target.value))}>
            {[20, 60, 120, 252].map(value => <option key={value} value={value}>{value} sessions</option>)}
          </select></label>
          <button className="button secondary" disabled={symbols.length < 2} onClick={() => void refresh()}>Calculate</button>
        </fieldset>
        {busy && <p role="status">Aligning saved daily prices…</p>}
        {error && <p role="alert">{error}</p>}
        {result && matches && <>
          <p>{result.latest_dates_aligned ? `Latest closes align on ${result.as_of}.` : 'Some holdings have missing or different latest close dates.'}</p>
          <div className="correlation-summary"><span><strong>{uniquePairs.length}</strong> comparable pairs</span><span><strong>{highlyAligned}</strong> pairs at or above 0.80</span><span><strong>{inverselyAligned}</strong> pairs at or below −0.30</span><button className="button secondary" type="button" onClick={exportCsv}><Download size={14}/>Export CSV</button></div>
          <div className="correlation-scroll ux-scroll" role="region" aria-label="Correlation matrix, scrollable" tabIndex={0}><table>
            <caption>Daily return correlations and matching intervals</caption>
            <thead><tr><th scope="col">Holding</th>{result.symbols.map(symbol => <th scope="col" key={symbol}>{symbol}</th>)}</tr></thead>
            <tbody>{result.matrix.map((row, i) => <tr key={result.symbols[i]}><th scope="row">{result.symbols[i]}</th>
              {row.map((pair, j) => <td key={result.symbols[j]} className={pair.value==null?'correlation-missing':pair.value>=0?'correlation-positive':'correlation-negative'} style={pair.value==null?undefined:{backgroundColor:pair.value>=0?`rgba(174,54,57,${0.06+Math.abs(pair.value)*0.18})`:`rgba(42,104,164,${0.06+Math.abs(pair.value)*0.18})`}} title={pair.first_interval_from && pair.last_interval_to ? `${pair.first_interval_from} to ${pair.last_interval_to}` : undefined}>
                <strong>{pair.value == null ? '—' : pair.value.toFixed(2)}</strong>
                <small>{pair.observations}/{sessions} intervals</small>
              </td>)}
            </tr>)}</tbody>
          </table></div>
          <p>{result.note} Correlation describes historical co-movement, not portfolio risk or future performance.</p>
        </>}
      </>}
    </div>
  </details>;
}
export default withPanelBoundary(HoldingCorrelation, 'Holding correlations');
