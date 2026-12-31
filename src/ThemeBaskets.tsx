import { useState } from 'react';
import { useFolioJson } from './useFolioJson';
import MethodNote from './MethodNote';
import { basketsView } from './themeBasketsLogic';
import './theme-baskets.css';

export default function ThemeBaskets() {
  const { data, loading } = useFolioJson<unknown>('/api/theme-baskets');
  const [win, setWin] = useState('3M');
  const view = basketsView(data, win);
  if (loading || !view) return null;  // an older service or no SPY history: no panel
  return <section className="panel tbk-panel" aria-labelledby="tbk-title">
    <h2 id="tbk-title">Theme baskets vs SPY and SMH</h2>
    <p className="tbk-note">Saved daily closes up to {view.asOf}. Each of your groups with two or more watched companies, equal weight. Pick a period to see what drove each group.</p>
    <MethodNote><p>Each group's change is the average of its members' own changes between two session dates SPY also has: the newest, and the newest at least 1 week, 1 month, 3 months or 1 year earlier. A name with no saved close on both dates is skipped and named, never filled in. Groups are your own lists, so editing a group changes its basket. Closes are as your price source adjusted them. It describes the past and is not a fund or advice.</p></MethodNote>
    <div className="tbk-picker" role="group" aria-label="Period for contributors">
      {view.windows.map(w => <button key={w.key} type="button" className={'tbk-chip' + (w.key === win ? ' tbk-on' : '')} aria-pressed={w.key === win} onClick={() => setWin(w.key)}>{w.key}</button>)}
    </div>
    <div className="tbk-scroll ux-scroll" tabIndex={0} role="region" aria-label="Theme basket returns"><table className="tbk-table">
      <thead><tr><th scope="col">Group</th>{view.windows.map(w => <th key={w.key} scope="col" className="tbk-num">{w.key}</th>)}</tr></thead>
      <tbody>{view.rows.map(r => <tr key={r.key} className={r.kind === 'benchmark' ? 'tbk-ref' : ''}>
        <th scope="row">{r.name}<span className="tbk-sub">{r.sub}{r.vsSpy ? ` · ${r.vsSpy}` : ''}</span>{r.detail && <span className="tbk-sub">{r.detail}</span>}</th>
        {r.cells.map((c, i) => <td key={i} className="tbk-num">{c}</td>)}</tr>)}</tbody></table></div>
  </section>;
}
