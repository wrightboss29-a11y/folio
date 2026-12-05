import { useMemo, useState } from 'react';
import type { Instrument } from './types';
import { formatVolumeRatio, rankVolumeRatios } from './volumeVsAverageLogic';
import './volume-vs-average.css';

export default function VolumeVsAverage({ instruments, onCompany }: { instruments: Instrument[]; onCompany?: (symbol: string) => void }) {
  const [lowestFirst, setLowestFirst] = useState(false);
  const rows = useMemo(() => rankVolumeRatios(instruments, lowestFirst), [instruments, lowestFirst]);
  return <section className="panel vva-panel" aria-labelledby="vva-title">
    <div className="panel-heading"><div><h2 id="vva-title">Volume vs 20-session average</h2><p>Latest completed session's volume divided by its 20-session average volume.</p></div>
      <button type="button" className="button secondary" onClick={() => setLowestFirst(value => !value)}>{lowestFirst ? 'Lowest first' : 'Highest first'}</button></div>
    {rows.length ? <div className="vva-scroll"><table className="vva-table" aria-labelledby="vva-title"><thead><tr><th scope="col">Symbol</th><th scope="col">Name</th><th scope="col" className="vva-num">Ratio</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.symbol}>
        <th scope="row">{onCompany ? <button type="button" className="vva-link" onClick={() => onCompany(row.symbol)}>{row.symbol}</button> : row.symbol}</th>
        <td className="vva-name">{row.name}</td><td className="vva-num">{formatVolumeRatio(row.ratio)}</td></tr>)}</tbody></table></div>
      : <p className="vva-empty">No tracked companies.</p>}
  </section>;
}
