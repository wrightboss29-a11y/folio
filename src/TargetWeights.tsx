import { useCallback, useEffect, useState } from 'react';
import { request } from './api';
import MethodNote from './MethodNote';
import { targetView, type TargetView } from './targetWeightsLogic';
import type { Instrument } from './types';
import './target-weights.css';

export default function TargetWeights({ instruments }: { instruments: Instrument[] }) {
  const [view, setView] = useState<TargetView | null>(null), [symbol, setSymbol] = useState(''), [percent, setPercent] = useState(''), [busy, setBusy] = useState(false), [message, setMessage] = useState('');
  const load = useCallback(() => request('/api/portfolio/target-weights').then(d => setView(targetView(d)), () => setView(null)), []);
  useEffect(() => { void load(); }, [load]);
  const eligible = instruments.filter(i => i.verified && i.status === 'watching');
  const run = async (job: () => Promise<unknown>, done: string) => { setBusy(true); setMessage(''); try { await job(); await load(); setMessage(done); } catch (e) { setMessage((e as Error).message); } finally { setBusy(false); } };
  if (!view) return null;
  const n = Number(percent);
  return <section className="panel twt-panel" aria-labelledby="twt-title">
    <h2 id="twt-title">Target weights</h2>
    <p className="twt-note">Your own target share for each holding, and how far today's weight is from it. Targets add up to {view.total}{view.targets.length ? `, leaving ${view.unassigned} unassigned` : ''}.</p>
    <div className="twt-form">
      <label>Holding<select value={symbol} onChange={e => setSymbol(e.target.value)}><option value="">Choose a company</option>{eligible.map(i => <option key={i.symbol} value={i.symbol}>{i.symbol} · {i.name}</option>)}</select></label>
      <label>Target (%)<input type="number" min="0.1" max="100" step="0.1" value={percent} onChange={e => setPercent(e.target.value)}/></label>
      <button type="button" className="button secondary" disabled={busy || !symbol || !Number.isFinite(n) || n < 0.1 || n > 100}
        onClick={() => void run(() => request('/api/portfolio/target-weights', { symbol, target_pct: n }), 'Target saved.')}>Save target</button>
    </div>
    {message && <p role="status" className="twt-note">{message}</p>}
    {view.reason ? <><p className="twt-note">{view.reason}</p>
      {view.targets.map(t => <p key={t.symbol} className="twt-note">{t.symbol}: target {t.target_pct}% <button type="button" className="text-button" disabled={busy} aria-label={`Remove ${t.symbol} target`} onClick={() => void run(() => request('/api/portfolio/target-weights/' + encodeURIComponent(t.symbol), undefined, 'DELETE'), 'Target removed.')}>Remove</button></p>)}
    </> : <>
      <div className="twt-scroll ux-scroll" tabIndex={0} role="region" aria-label="Weights against targets"><table className="twt-table">
        <thead><tr><th scope="col">Holding</th><th scope="col">Weight</th><th scope="col">Target</th><th scope="col">Distance</th><th scope="col"><span className="twt-hide">Remove</span></th></tr></thead>
        <tbody>{view.rows.map(r => <tr key={r.symbol}><th scope="row">{r.symbol}{!r.held && <span className="twt-sub">not held</span>}</th><td>{r.weight}</td><td>{r.target}</td>
          <td className={`twt-${r.tone}`}>{r.drift}{r.tone !== 'none' && <span className="twt-sub">{r.tone === 'over' ? 'over target' : 'under target'}</span>}</td>
          <td>{r.target !== 'No target' && <button type="button" className="text-button" disabled={busy} aria-label={`Remove ${r.symbol} target`} onClick={() => void run(() => request('/api/portfolio/target-weights/' + encodeURIComponent(r.symbol), undefined, 'DELETE'), 'Target removed.')}>Remove</button>}</td></tr>)}</tbody></table></div>
      {view.dates && <p className="twt-note">{view.dates}</p>}
    </>}
    <MethodNote><p>{view.note}</p></MethodNote>
  </section>;
}
