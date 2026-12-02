import { useEffect, useMemo, useState } from 'react';
import { withPanelBoundary } from './PanelBoundary';
import { ArrowDownRight, ArrowUpRight, BarChart3, Plus, X } from 'lucide-react';
import { request } from './api';
import type { Bar, Instrument } from './types';
import './peer-price-comparison.css';

type Horizon = '1M' | '3M' | '1Y';
type History = Record<string, Bar[]>;
const LIMIT: Record<Horizon, number> = { '1M': 21, '3M': 63, '1Y': 252 };
const COLORS = ['#377a55', '#bf8434', '#6279a7', '#a65e58', '#8772a9'];
const CORE = ['NVDA', 'AVGO', 'MU', 'INTC', 'SMCI', 'NBIS'];
const returnText = (value: number) => `${value > 0 ? '+' : ''}${value.toFixed(2)}%`;

function PeerPriceComparison({ instruments, pricesConfigured, onConnect }: { instruments: Instrument[]; pricesConfigured: boolean; onConnect: () => void }) {
  const tracked = useMemo(() => instruments.filter(item => item.verified && item.status === 'watching').sort((a, b) => a.symbol.localeCompare(b.symbol)), [instruments]);
  const [symbols, setSymbols] = useState<string[]>(() => {
    const available = new Set(tracked.map(item => item.symbol));
    const preferred = CORE.filter(symbol => available.has(symbol)).slice(0, 3);
    return preferred.length >= 2 ? preferred : tracked.slice(0, 3).map(item => item.symbol);
  });
  const [candidate, setCandidate] = useState('');
  const [horizon, setHorizon] = useState<Horizon>('3M');
  const [histories, setHistories] = useState<History>({});
  const [loading, setLoading] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [hover, setHover] = useState<number | null>(null);
  const symbolsKey = symbols.join('|');

  useEffect(() => {
    if (!symbols.length) { setHistories({}); setLoading(false); return; }
    let active = true;
    setLoading(true);
    setErrors([]);
    Promise.all(symbols.map(async symbol => {
      try {
        const result = await request<{ bars: Bar[] }>(`/api/history/${encodeURIComponent(symbol)}`);
        return { symbol, bars: result.bars, error: '' };
      } catch (error) {
        return { symbol, bars: [], error: `${symbol}: ${(error as Error).message}` };
      }
    })).then(results => {
      if (!active) return;
      setHistories(Object.fromEntries(results.map(result => [result.symbol, result.bars])));
      setErrors(results.filter(result => result.error).map(result => result.error));
      setLoading(false);
    });
    return () => { active = false; };
  }, [symbolsKey]);

  const aligned = useMemo(() => {
    if (symbols.length < 2) return { dates: [] as string[], series: [] as { symbol: string; values: number[]; source: string }[] };
    const bySymbol = symbols.map(symbol => {
      const map = new Map<string, number>();
      for (const bar of histories[symbol] || []) if (Number.isFinite(bar.close) && bar.close > 0) map.set(bar.date, bar.close);
      return { symbol, map, source: histories[symbol]?.at(-1)?.source || 'Saved daily bars' };
    });
    const commonDates = [...bySymbol[0].map.keys()].filter(date => bySymbol.every(item => item.map.has(date))).sort();
    const dates = commonDates.slice(-LIMIT[horizon]);
    const series = bySymbol.map(item => {
      const first = item.map.get(dates[0] || '') || 0;
      return { symbol: item.symbol, values: dates.map(date => first ? ((item.map.get(date)! / first) - 1) * 100 : 0), source: item.source };
    });
    return { dates, series };
  }, [histories, horizon, symbolsKey]);

  const values = aligned.series.flatMap(item => item.values);
  const rawMin = values.length ? Math.min(0, ...values) : -1;
  const rawMax = values.length ? Math.max(0, ...values) : 1;
  const pad = Math.max((rawMax - rawMin) * .12, .35);
  const min = rawMin - pad, max = rawMax + pad;
  const plotWidth = 680, plotHeight = 210, plotTop = 20, baselineY = plotTop + ((max - 0) / (max - min)) * plotHeight;
  const getX = (index: number) => index / Math.max(1, aligned.dates.length - 1) * plotWidth;
  const getY = (value: number) => plotTop + ((max - value) / (max - min || 1)) * plotHeight;
  const hoveredDate = hover == null ? null : aligned.dates[hover];
  const shownIndex = hover ?? Math.max(0, aligned.dates.length - 1);
  const availableToAdd = tracked.filter(item => !symbols.includes(item.symbol));

  function addSymbol() {
    if (!candidate || symbols.length >= 5 || symbols.includes(candidate)) return;
    setSymbols(current => [...current, candidate]);
    setCandidate('');
    setHover(null);
  }

  function removeSymbol(symbol: string) {
    setSymbols(current => current.filter(item => item !== symbol));
    setHover(null);
  }

  return <section className="panel peer-price-comparison" aria-label="Peer price comparison">
    <header className="peer-price-header">
      <div><div className="eyebrow">PRICE ACTION · NORMALIZED PERFORMANCE</div><h2>Compare price paths</h2><p>Each line starts at 0% on the first shared completed session. Exact date alignment avoids comparing different starting days.</p></div>
      <span className="peer-price-stamp"><BarChart3 size={14}/>{aligned.dates.length ? `${aligned.dates.length} shared sessions` : 'Daily closes · returns exclude dividends'}</span>
    </header>
    <div className="peer-price-controls">
      <div className="peer-price-picks" aria-label="Companies being compared">{symbols.map((symbol, index) => <button key={symbol} type="button" className="peer-price-chip" onClick={() => removeSymbol(symbol)} title={`Remove ${symbol}`}><i style={{ background: COLORS[index % COLORS.length] }}/>{symbol}<X size={12}/></button>)}
        <label className="peer-price-add"><span className="sr-only">Add company to comparison</span><select aria-label="Add company to comparison" value={candidate} disabled={symbols.length >= 5 || availableToAdd.length === 0} onChange={event => setCandidate(event.target.value)}><option value="">Add company…</option>{availableToAdd.map(item => <option key={item.symbol} value={item.symbol}>{item.symbol} · {item.name}</option>)}</select><button type="button" className="button secondary" disabled={!candidate || symbols.length >= 5} onClick={addSymbol}><Plus size={13}/>Add</button></label>
      </div>
      <div className="peer-price-horizons" role="group" aria-label="Comparison period">{(['1M', '3M', '1Y'] as const).map(item => <button key={item} type="button" className={horizon === item ? 'selected' : ''} aria-pressed={horizon === item} onClick={() => { setHorizon(item); setHover(null); }}>{item}</button>)}</div>
    </div>

    {loading ? <div className="peer-price-empty" role="status">Loading saved daily history for {symbols.length} companies…</div>
      : symbols.length < 2 ? <div className="peer-price-empty"><strong>Select at least two companies.</strong><p>Add another tracked name to compare price performance.</p></div>
      : aligned.dates.length < 2 ? <div className="peer-price-empty"><strong>{pricesConfigured ? 'No shared daily history is available for this comparison.' : 'Price history is not connected.'}</strong><p>{pricesConfigured ? 'Check the selected companies and the connected provider. Folio needs at least two matching completed sessions for every selected name.' : 'Connect an existing price provider to load daily history. Folio will not estimate or fill in missing prices.'}</p>{!pricesConfigured && <button type="button" className="button secondary" onClick={onConnect}>Connect price data</button>}</div>
      : <>
        <div className="peer-price-chart-wrap"><svg viewBox="0 0 760 264" role="img" aria-label={`${symbols.join(', ')} normalized ${horizon} price comparison`} onMouseLeave={() => setHover(null)} onMouseMove={event => { const rect = event.currentTarget.getBoundingClientRect(); const plottedX = Math.max(0, Math.min(plotWidth, (event.clientX - rect.left) / rect.width * 760)); setHover(Math.round(plottedX / plotWidth * (aligned.dates.length - 1))); }}>
          {[0, 1, 2, 3].map(index => { const value = max - ((max - min) * index / 3); const y = getY(value); return <g key={index}><line x1="0" y1={y} x2={plotWidth} y2={y} className="peer-price-grid"/><text x="690" y={y + 3} className="peer-price-axis">{returnText(value)}</text></g>; })}
          <line x1="0" y1={baselineY} x2={plotWidth} y2={baselineY} className="peer-price-baseline"/>
          {aligned.series.map((item, seriesIndex) => <polyline key={item.symbol} points={item.values.map((value, index) => `${getX(index)},${getY(value)}`).join(' ')} fill="none" stroke={COLORS[seriesIndex % COLORS.length]} strokeWidth={hover == null ? 2.3 : 2} strokeLinejoin="round" strokeLinecap="round"/>)}
          {hover != null && <line x1={getX(hover)} y1={plotTop} x2={getX(hover)} y2={plotTop + plotHeight} className="peer-price-crosshair"/>}
          {aligned.series.map((item, index) => <circle key={item.symbol} cx={getX(shownIndex)} cy={getY(item.values[shownIndex])} r="3.4" fill={COLORS[index % COLORS.length]} stroke="white" strokeWidth="1.4"/>)}
          <text x="0" y="253" className="peer-price-date">{aligned.dates[0]}</text><text x={plotWidth - 2} y="253" textAnchor="end" className="peer-price-date">{aligned.dates.at(-1)}</text>
        </svg></div>
        <div className="peer-price-legend">{aligned.series.map((item, index) => { const value = item.values[shownIndex] ?? 0; const Icon = value >= 0 ? ArrowUpRight : ArrowDownRight; return <article key={item.symbol}><span><i style={{ background: COLORS[index % COLORS.length] }}/>{item.symbol}</span><strong className={value >= 0 ? 'positive' : 'negative'}><Icon size={13}/>{returnText(value)}</strong></article>; })}</div>
        <p className="peer-price-asof">{hoveredDate ? `Selected shared session · ${hoveredDate}` : `As of ${aligned.dates.at(-1)} · ${horizon} window · ${aligned.dates.length} exact shared dates`}. {aligned.series.map(item => item.source).filter((value, index, sourceList) => sourceList.indexOf(value) === index).join(' · ')}</p>
      </>}
    {!loading && errors.length > 0 && <p className="peer-price-errors" role="status">Some history requests need attention: {errors.join(' · ')}</p>}
  </section>;
}
export default withPanelBoundary(PeerPriceComparison, 'Price comparison');
