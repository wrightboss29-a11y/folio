import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { BarChart3, Copy, Download, ExternalLink, Image as ImageIcon, LineChart, TrendingUp } from 'lucide-react';
import type { Bar, EventItem, Instrument } from './types';
import { dateKeyInTimeZone } from './calendar';
import { barsCsv, computeKeyStats, latestSession, validBars } from './chartStats';
import type { Stat } from './chartStats';
import { canCopyImage, copySvgPng, downloadSvgPng, downloadText } from './chartExport';
import { readChartPrefs, saveChartPrefs, zoomRange } from './chartPrefs';
import type { ChartKind, ChartRange } from './chartPrefs';
import { priceAtFraction, priceDomain, priceFraction } from './chartScale';
import { barCopyText } from './chartCopy';
import { normalizedOverlay } from './chartCompare';
import { copyText } from './clipboard';
import { marketPriceFeedInfo } from './marketPriceFeed';
import { sessionBarVwap } from './intradayIndicators';
import './price-action-chart.css';
import './chart-key-stats.css';
import './chart-compare.css';

type Range = ChartRange;
type ChartType = ChartKind;
type Props = {
  bars: Bar[];
  intradayBars?: Bar[];
  events?: EventItem[];
  symbol: string;
  companyName?: string;
  pricesConfigured?: boolean;
  timeZone?: string;
  onConnectPrices?: () => void;
  /** Saved snapshot for this company; supplies previous close, open, high, low and volume when it is from the same session. */
  marketQuote?: Instrument['market_quote'];
  /** Whether the price requests are still running or failed, so an empty chart can say why. */
  loadState?: 'loading' | 'error' | 'ready';
  onRetry?: () => void;
  /** Symbols offered for the compare line, and how to load their saved daily bars. Both are needed for the control to appear. */
  compareChoices?: string[];
  loadCompareBars?: (symbol: string) => Promise<Bar[]>;
};

const PLOT_WIDTH = 680;
const VIEW_WIDTH = 760;
const PRICE_BOTTOM = 195;
const VOLUME_BOTTOM = 260;

const orderedBars = validBars;

function computeSMA(bars: Bar[], period: number): (number | null)[] {
  const result: (number | null)[] = [];
  let sum = 0;
  for (let index = 0; index < bars.length; index++) {
    sum += bars[index].close;
    if (index >= period) sum -= bars[index - period].close;
    result.push(index >= period - 1 ? sum / period : null);
  }
  return result;
}

function formatBarDate(value: string, intraday: boolean, timeZone?: string) {
  const dayOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
  const parsed = new Date(dayOnly ? `${value}T12:00:00` : value);
  if (!Number.isFinite(parsed.getTime())) return value;
  try {
    return intraday
      ? new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone }).format(parsed)
      : new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone }).format(parsed);
  } catch {
    return parsed.toLocaleString('en-US', intraday
      ? { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }
      : { month: 'short', day: 'numeric', year: 'numeric' });
  }
}

const lastBarDay = (bars: Bar[]) => bars.at(-1)?.date.slice(0, 10);

function money(value: number | undefined) {
  return value == null || !Number.isFinite(value) ? '—' : new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value);
}

function volumeLabel(value: number) {
  if (!Number.isFinite(value)) return '—';
  if (value >= 1_000_000_000) return `${(value / 1_000_000_000).toFixed(2)}B`;
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}K`;
  return String(Math.round(value));
}

function chartDay(value: string, timeZone?: string) {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return '';
  try { return dateKeyInTimeZone(date, timeZone || 'America/New_York'); }
  catch { return date.toISOString().slice(0, 10); }
}

function safeSourceUrl(value: string) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.username && !url.password ? url.href : undefined;
  } catch { return undefined; }
}

function sourceKind(kind: string) {
  return kind === 'filing' ? 'SEC filing' : kind === 'earnings' ? 'Dated earnings' : kind === 'company' ? 'Issuer update' : 'Ticker-linked news';
}

export default function InteractiveProChart({ bars, intradayBars = [], events = [], symbol, companyName, pricesConfigured = false, timeZone, onConnectPrices, marketQuote, loadState = 'ready', onRetry, compareChoices = [], loadCompareBars }: Props) {
  const [saved] = useState(readChartPrefs);
  const [range, setRange] = useState<Range>(saved.range);
  const [chartType, setChartType] = useState<ChartType>(saved.chartType);
  const [showSMA20, setShowSMA20] = useState(saved.sma20);
  const [showSMA50, setShowSMA50] = useState(saved.sma50);
  const [showSMA200, setShowSMA200] = useState(saved.sma200);
  const [showIntradayVwap, setShowIntradayVwap] = useState(true);
  const [showVwapBands, setShowVwapBands] = useState(false);
  const [showVolume, setShowVolume] = useState(saved.volume);
  const [logScale, setLogScale] = useState(saved.log);
  const [compareSymbol, setCompareSymbol] = useState('');
  const [compareBars, setCompareBars] = useState<Bar[]>([]);
  const [compareState, setCompareState] = useState<'idle' | 'loading' | 'error'>('idle');
  const compareLoader = useRef(loadCompareBars);
  compareLoader.current = loadCompareBars;
  useEffect(() => {
    if (!compareSymbol || !compareLoader.current) { setCompareBars([]); setCompareState('idle'); return; }
    let active = true;
    setCompareState('loading');
    compareLoader.current(compareSymbol)
      .then(next => { if (active) { setCompareBars(next); setCompareState('idle'); } })
      .catch(() => { if (active) { setCompareBars([]); setCompareState('error'); } });
    return () => { active = false; };
  }, [compareSymbol]);
  // 1D is a quick look, not a lasting choice: the next chart opens on the last longer range.
  const lastRange = useRef<Range>(saved.range);
  useEffect(() => {
    if (range !== '1D') lastRange.current = range;
    saveChartPrefs({ range: lastRange.current, chartType, sma20: showSMA20, sma50: showSMA50, sma200: showSMA200, volume: showVolume, log: logScale });
  }, [range, chartType, showSMA20, showSMA50, showSMA200, showVolume, logScale]);
  const [hover, setHover] = useState<number | null>(null);
  const [announce, setAnnounce] = useState<number | null>(null);
  const [exportNote, setExportNote] = useState('');
  const svgRef = useRef<SVGSVGElement>(null);
  // App reuses this chart when another company is picked: a bar chosen on the old company must not stay selected on the new one.
  const [shownSymbol, setShownSymbol] = useState(symbol);
  if (shownSymbol !== symbol) { setShownSymbol(symbol); setHover(null); setAnnounce(null); if (compareSymbol === symbol) setCompareSymbol(''); }

  const dailyBars = useMemo(() => orderedBars(bars), [bars]);
  // 1D shows one session: the newest saved day, never a run of several days.
  const session = useMemo(() => latestSession(intradayBars, timeZone || 'America/New_York'), [intradayBars, timeZone]);
  const minuteBars = session.bars;
  const intraday = range === '1D';
  const sourceBars = intraday ? minuteBars : dailyBars;
  const dailySMA20 = useMemo(() => computeSMA(dailyBars, 20), [dailyBars]);
  const dailySMA50 = useMemo(() => computeSMA(dailyBars, 50), [dailyBars]);
  const dailySMA200 = useMemo(() => computeSMA(dailyBars, 200), [dailyBars]);
  const count = intraday ? minuteBars.length : range === 9999 ? sourceBars.length : Math.min(range, sourceBars.length);
  const startIndex = Math.max(0, sourceBars.length - count);
  const slice = useMemo(() => sourceBars.slice(startIndex), [sourceBars, startIndex]);
  const sessionVwap = useMemo(() => intraday ? sessionBarVwap(slice) : null, [intraday, slice]);
  const s20 = intraday ? [] : dailySMA20.slice(startIndex);
  const s50 = intraday ? [] : dailySMA50.slice(startIndex);
  const s200 = intraday ? [] : dailySMA200.slice(startIndex);
  // Memoized: pointer moves re-render on every pixel, and the overlay re-sorts all compare bars.
  const compareValues = useMemo(() => !intraday && compareSymbol && compareBars.length ? normalizedOverlay(slice, orderedBars(compareBars)) : [], [intraday, compareSymbol, compareBars, slice]);
  const compareDays = compareValues.filter(value => value != null).length;
  const safeHover = hover != null && hover < slice.length ? hover : null;
  const activeIdx = safeHover ?? Math.max(0, slice.length - 1);
  const currentBar = slice[activeIdx];
  const previousBar = activeIdx > 0 ? slice[activeIdx - 1] : undefined;
  const currentMovePct = currentBar && previousBar && previousBar.close > 0
    ? (currentBar.close / previousBar.close - 1) * 100 : null;
  const stats = useMemo(() => computeKeyStats(intraday ? 'intraday' : 'daily', slice, dailyBars, marketQuote, timeZone || 'America/New_York'), [intraday, slice, dailyBars, marketQuote, timeZone]);
  const refClose = stats.previousClose.value;
  const vsRefPct = currentBar && refClose ? (currentBar.close / refClose - 1) * 100 : null;

  const hasOHLC = slice.length > 0 && slice.every(item => {
    const open = item.open, high = item.high, low = item.low;
    return open != null && high != null && low != null && [open, high, low].every(Number.isFinite)
      && low > 0 && high >= low && open >= low && open <= high && item.close >= low && item.close <= high;
  });
  const drawnType: ChartType = chartType === 'candles' && hasOHLC ? 'candles' : 'line';

  let rawMin = Infinity, rawMax = -Infinity, maxVolume = 1;
  for (const item of slice) {
    const low = item.low != null && Number.isFinite(item.low) ? item.low : item.close;
    const high = item.high != null && Number.isFinite(item.high) ? item.high : item.close;
    rawMin = Math.min(rawMin, low);
    rawMax = Math.max(rawMax, high);
    maxVolume = Math.max(maxVolume, Number.isFinite(item.volume) ? item.volume : 0);
  }
  for (const values of [showSMA20 ? s20 : [], showSMA50 ? s50 : [], showSMA200 ? s200 : [], compareValues]) {
    for (const value of values) if (value != null && Number.isFinite(value)) {
      rawMin = Math.min(rawMin, value);
      rawMax = Math.max(rawMax, value);
    }
  }
  const vwapValues = intraday && showIntradayVwap ? (sessionVwap?.points.map(point => point?.value ?? null) || []) : [];
  const vwapBandValues = intraday && showVwapBands ? (sessionVwap?.points.flatMap(point => point ? [point.upper1, point.lower1, point.upper2, point.lower2] : []) || []) : [];
  for (const value of [...vwapValues, ...vwapBandValues]) if (value != null && Number.isFinite(value)) {
    rawMin = Math.min(rawMin, value);
    rawMax = Math.max(rawMax, value);
  }
  if (refClose != null && slice.length) { rawMin = Math.min(rawMin, refClose); rawMax = Math.max(rawMax, refClose); }
  const domain = priceDomain(rawMin, rawMax, logScale);
  const priceY = (value: number) => PRICE_BOTTOM - priceFraction(value, domain) * 170;
  const volumeY = (value: number) => VOLUME_BOTTOM - (Math.max(0, value) / maxVolume) * 42;
  const getX = (index: number) => index / Math.max(1, slice.length - 1) * PLOT_WIDTH;
  const candleWidth = Math.max(1.2, Math.min(12, PLOT_WIDTH / Math.max(1, slice.length) * .7));
  const linePoints = slice.map((item, index) => `${getX(index)},${priceY(item.close)}`).join(' ');
  const makeSMAPath = (values: (number | null)[]) => values.reduce((path, value, index) => {
    if (value == null || !Number.isFinite(value)) return path;
    const point = `${getX(index)},${priceY(value)}`;
    return path ? `${path} L ${point}` : `M ${point}`;
  }, '');
  // Unlike the moving averages, a missing day lifts the pen: the compare line never bridges days it has no bar for.
  const comparePath = compareValues.reduce<{ path: string; pen: boolean }>((state, value, index) => {
    if (value == null || !Number.isFinite(value)) return { path: state.path, pen: false };
    return { path: `${state.path}${state.pen ? ' L' : ' M'} ${getX(index)},${priceY(value)}`, pen: true };
  }, { path: '', pen: false }).path.trim();
  const makeStudyPath = (values: (number | null)[]) => {
    let path = '', connected = false;
    values.forEach((value, index) => {
      if (value == null || !Number.isFinite(value)) { connected = false; return; }
      path += `${connected ? ' L ' : 'M '}${getX(index)},${priceY(value)}`;
      connected = true;
    });
    return path;
  };
  const sma20Path = showSMA20 && !intraday ? makeSMAPath(s20) : '';
  const sma50Path = showSMA50 && !intraday ? makeSMAPath(s50) : '';
  const sma200Path = showSMA200 && !intraday ? makeSMAPath(s200) : '';
  const vwapPath = intraday && showIntradayVwap && sessionVwap ? makeStudyPath(sessionVwap.points.map(point => point?.value ?? null)) : '';
  const bandPath = (key: 'upper1'|'lower1'|'upper2'|'lower2') => intraday && showVwapBands && sessionVwap
    ? makeStudyPath(sessionVwap.points.map(point => point?.[key] ?? null)) : '';
  const lower2Path = bandPath('lower2'), upper2Path = bandPath('upper2');
  const lower1Path = bandPath('lower1'), upper1Path = bandPath('upper1');
  const firstBar = slice[0], lastBar = slice.at(-1);
  const source = lastBar?.source || 'Saved price history';
  const firstDay = firstBar ? chartDay(firstBar.date, timeZone) : '';
  const lastDay = lastBar ? chartDay(lastBar.date, timeZone) : '';
  const chartSources = events.filter(item => {
    if (item.symbol !== symbol || !['news', 'company', 'filing', 'earnings'].includes(item.kind)) return false;
    const day = chartDay(item.occurs_at || item.published_at, timeZone);
    return !!day && !!firstDay && !!lastDay && day >= firstDay && day <= lastDay;
  }).sort((a, b) => Date.parse(b.occurs_at || b.published_at) - Date.parse(a.occurs_at || a.published_at));

  const tz = timeZone || 'America/New_York';
  const failed = loadState === 'error' && slice.length < 2;
  const loadingNow = loadState === 'loading' && slice.length < 2;
  const rangeLabel = intraday ? '1D' : range === 5 ? '5D' : range === 21 ? '1M' : range === 63 ? '3M' : range === 126 ? '6M' : range === 252 ? '1Y' : 'All';
  const feedLabel = stats.feed ? marketPriceFeedInfo(stats.feed).shortName : '';
  const statLabel = (item: Stat, format: (value: number) => string) => item.value == null ? '—' : format(item.value);
  const statTitle = (item: Stat) => item.source === 'snapshot' ? `Saved ${feedLabel || 'provider'} snapshot` : item.source === 'minute-bars' ? 'Saved minute bars; covers only the saved part of the session' : item.source === 'daily-bar' ? 'Saved daily bar' : 'Not available in saved data';
  const missingStats = ([['Previous close', stats.previousClose], ['Open', stats.open], ['High', stats.high], ['Low', stats.low], ['Volume', stats.volume]] as [string, Stat][]).filter(([, item]) => item.value == null).map(([name]) => name);
  // Screen readers hear only keyboard moves and taps, not every pointer move.
  const liveBar = announce != null && announce < slice.length ? slice[announce] : undefined;
  // Same reference as the visible header: the prior day's close for minute bars, the previous bar for daily bars.
  const liveRef = intraday ? refClose : announce != null && announce > 0 ? slice[announce - 1]?.close : null;
  const liveVsRef = liveBar && liveRef ? (liveBar.close / liveRef - 1) * 100 : null;
  const readout = liveBar ? `${formatBarDate(liveBar.date, intraday, timeZone)}: open ${money(liveBar.open)}, high ${money(liveBar.high)}, low ${money(liveBar.low)}, close ${money(liveBar.close)}, volume ${volumeLabel(liveBar.volume)}${liveVsRef != null ? `, ${liveVsRef >= 0 ? '+' : ''}${liveVsRef.toFixed(2)} percent versus previous close` : ''}` : '';
  const pointAt = (event: PointerEvent<SVGSVGElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const plottedX = Math.max(0, Math.min(PLOT_WIDTH, (event.clientX - rect.left) / rect.width * VIEW_WIDTH));
    const index = Math.round(plottedX / PLOT_WIDTH * (slice.length - 1));
    setHover(index);
    return index;
  };
  const onChartKey = (event: KeyboardEvent<SVGSVGElement>) => {
    if (event.key === '+' || event.key === '=' || event.key === '-' || event.key === '_') {
      event.preventDefault();
      setRange(value => zoomRange(value, event.key === '+' || event.key === '=' ? 'in' : 'out'));
      setHover(null);
      return;
    }
    if (!slice.length) return;
    const last = slice.length - 1, at = safeHover ?? last;
    const next = event.key === 'ArrowLeft' ? Math.max(0, at - 1) : event.key === 'ArrowRight' ? Math.min(last, at + 1) : event.key === 'Home' ? 0 : event.key === 'End' ? last : event.key === 'Escape' ? null : undefined;
    if (next === undefined) return;
    event.preventDefault();
    setHover(next);
    setAnnounce(next);
  };
  const fileStem = `folio-${symbol}-${rangeLabel}-${(intraday ? session.day : lastBarDay(slice)) || 'no-data'}`;
  const exportCsv = () => { setExportNote(''); downloadText(barsCsv(slice, symbol, rangeLabel, tz), `${fileStem}.csv`); };
  const captionLines = () => [`${symbol}${companyName ? ` · ${companyName}` : ''} · ${rangeLabel}${domain.log ? ' · log scale' : ''}`, `${slice.length} saved ${intraday ? 'minute' : 'daily'} bars · ${firstBar ? formatBarDate(firstBar.date, intraday, timeZone) : ''} to ${lastBar ? formatBarDate(lastBar.date, intraday, timeZone) : ''} · ${source}`, 'Saved prices, not a live quote. Moves do not explain their cause.'];
  const exportPng = () => {
    if (!svgRef.current) return;
    setExportNote('');
    void downloadSvgPng(svgRef.current, `${fileStem}.png`, captionLines())
      .catch(reason => setExportNote(reason instanceof Error ? reason.message : 'The chart image could not be saved.'));
  };
  const copyImage = () => {
    if (!svgRef.current) return;
    setExportNote('');
    void copySvgPng(svgRef.current, captionLines())
      .then(() => setExportNote('Chart image copied.'))
      .catch(reason => setExportNote(reason instanceof Error ? reason.message : 'The chart image could not be copied.'));
  };
  const copyPoint = () => {
    if (!currentBar) return;
    void copyText(barCopyText(symbol, formatBarDate(currentBar.date, intraday, timeZone), currentBar))
      .then(ok => setExportNote(ok ? 'Price and time copied.' : 'The browser blocked copying.'));
  };

  return <section className="price-action-chart" aria-label={`${symbol} price action`}>
    <header className="price-action-header">
      <div className="price-action-title">
        <div className="price-action-symbol">{symbol}<span>{companyName || ''}</span></div>
        <div className="price-action-value"><strong>{money(currentBar?.close)}</strong>
          {(() => { const move = intraday && vsRefPct != null ? vsRefPct : currentMovePct; return move != null && <span className={move >= 0 ? 'positive' : 'negative'}>{move > 0 ? '+' : ''}{move.toFixed(2)}% <small>{intraday && vsRefPct != null ? 'vs previous close' : 'vs prior bar'}</small></span>; })()}
          <small>{currentBar ? formatBarDate(currentBar.date, intraday, timeZone) : 'No price point selected'}</small>
        </div>
      </div>
      {currentBar && <div className="price-action-ohlc" aria-label="Selected bar details">
        <span>O <b>{money(currentBar.open)}</b></span><span>H <b>{money(currentBar.high)}</b></span>
        <span>L <b>{money(currentBar.low)}</b></span><span>C <b>{money(currentBar.close)}</b></span>
        <span>Vol <b>{volumeLabel(currentBar.volume)}</b></span>
      </div>}
    </header>

    {stats.price.value != null && <div className="chart-key-stats">
      <dl aria-label={`${symbol} key statistics, ${intraday ? 'latest saved session' : 'latest saved daily bar'}`}>
        <div><dt>Price</dt><dd title={statTitle(stats.price)}>{statLabel(stats.price, money)}</dd></div>
        <div><dt>Change</dt><dd className={stats.change == null ? '' : stats.change >= 0 ? 'positive' : 'negative'} title={stats.change == null ? 'Needs a saved previous close' : 'Versus the previous close'}>{stats.change == null ? '—' : `${stats.change > 0 ? '+' : ''}${money(stats.change)} (${stats.changePct! > 0 ? '+' : ''}${stats.changePct!.toFixed(2)}%)`}</dd></div>
        <div><dt>Previous close</dt><dd title={statTitle(stats.previousClose)}>{statLabel(stats.previousClose, money)}</dd></div>
        <div><dt>Open</dt><dd title={statTitle(stats.open)}>{statLabel(stats.open, money)}</dd></div>
        <div><dt>High</dt><dd title={statTitle(stats.high)}>{statLabel(stats.high, money)}</dd></div>
        <div><dt>Low</dt><dd title={statTitle(stats.low)}>{statLabel(stats.low, money)}</dd></div>
        <div><dt>Volume</dt><dd title={statTitle(stats.volume)}>{statLabel(stats.volume, volumeLabel)}</dd></div>
      </dl>
      <small>{intraday ? `Latest saved session${stats.day ? ` · ${stats.day}` : ''}` : `Latest saved daily bar${stats.day ? ` · ${stats.day}` : ''}`}{feedLabel && stats.asOf && intraday ? ` · ${feedLabel} ${formatBarDate(stats.asOf, true, timeZone)}` : ''}{[stats.price, stats.open, stats.high, stats.low, stats.volume].some(item => item.source === 'minute-bars') ? ' · open, high, low and volume from saved minute bars cover only the saved part of the session' : ''}{missingStats.length ? ` · not available: ${missingStats.join(', ').toLowerCase()}` : ''}</small>
    </div>}

    <div className="price-action-toolbar">
      <div className="price-action-control-row" role="group" aria-label="Chart display">
        <button type="button" className={range === '1D' ? 'selected' : ''} aria-pressed={range === '1D'} onClick={() => { setRange('1D'); setHover(null); }}>1D</button>
        <button type="button" className={drawnType === 'candles' ? 'selected' : ''} disabled={!hasOHLC} aria-pressed={drawnType === 'candles'} title={hasOHLC ? 'Show candlesticks' : 'Candlesticks require complete open, high, low and close data'} onClick={() => setChartType('candles')}><BarChart3 size={13}/> Candles</button>
        <button type="button" className={drawnType === 'line' ? 'selected' : ''} aria-pressed={drawnType === 'line'} onClick={() => setChartType('line')}><LineChart size={13}/> Line</button>
        <button type="button" className={domain.log ? 'selected' : ''} aria-pressed={logScale} title="Log scale: equal vertical distances are equal percentage moves. Needs every shown price above zero." onClick={() => setLogScale(value => !value)}>Log</button>
      </div>
      <div className="price-action-control-row" role="group" aria-label="Price history range">
        {([5, 21, 63, 126, 252, 9999] as const).map(value => <button key={value} type="button" className={range === value ? 'selected' : ''} aria-pressed={range === value} onClick={() => { setRange(value); setHover(null); }}>{value === 5 ? '5D' : value === 21 ? '1M' : value === 63 ? '3M' : value === 126 ? '6M' : value === 252 ? '1Y' : 'All'}</button>)}
      </div>
      {!intraday && <div className="price-action-overlays" role="group" aria-label="Chart overlays">
        <button type="button" aria-pressed={showSMA20} className={showSMA20 ? 'active sma20' : ''} onClick={() => setShowSMA20(value => !value)}>SMA 20</button>
        <button type="button" aria-pressed={showSMA50} className={showSMA50 ? 'active sma50' : ''} onClick={() => setShowSMA50(value => !value)}>SMA 50</button>
        <button type="button" aria-pressed={showSMA200} className={showSMA200 ? 'active sma200' : ''} onClick={() => setShowSMA200(value => !value)}>SMA 200</button>
      </div>}
      {!intraday && loadCompareBars && compareChoices.filter(item => item !== symbol).length > 0 && <label className="chart-compare">Compare with
        <select value={compareSymbol} onChange={event => setCompareSymbol(event.target.value)}><option value="">Nothing</option>{compareChoices.filter(item => item !== symbol).map(item => <option key={item} value={item}>{item}</option>)}</select></label>}
      <div className="chart-export" role="group" aria-label="Export the data shown"><button type="button" disabled={!slice.length} onClick={exportCsv} title="Save the bars shown as a CSV file"><Download size={13}/> CSV</button><button type="button" disabled={slice.length < 2} onClick={exportPng} title="Save the chart as shown as a PNG image"><ImageIcon size={13}/> PNG</button>{canCopyImage() && <button type="button" disabled={slice.length < 2} onClick={copyImage} title="Copy the chart as an image to paste elsewhere"><Copy size={13}/> Image</button>}<button type="button" disabled={!currentBar} onClick={copyPoint} title="Copy the selected bar's price and time as text. Move the pointer or use the arrow keys to choose a bar."><Copy size={13}/> Point</button></div>      {intraday && <div className="price-action-overlays" role="group" aria-label="Intraday chart overlays">
        <button type="button" aria-pressed={showIntradayVwap} disabled={!sessionVwap?.barCount} className={showIntradayVwap ? 'active vwap' : ''} onClick={() => setShowIntradayVwap(value => !value)}>Session VWAP</button>
        <button type="button" aria-pressed={showVwapBands} disabled={!sessionVwap?.barCount} className={showVwapBands ? 'active vwap-band' : ''} onClick={() => setShowVwapBands(value => !value)}>VWAP σ bands</button>
      </div>}
      <button type="button" className={`price-action-volume ${showVolume ? 'active' : ''}`} aria-pressed={showVolume} onClick={() => setShowVolume(value => !value)}>Volume</button>
    </div>
    {exportNote && <p className="chart-key-stats-note" role="status">{exportNote}</p>}

    {slice.length > 1 ? <div className="price-action-canvas">
      <svg ref={svgRef} viewBox={`0 0 ${VIEW_WIDTH} 275`} role="img" tabIndex={0} aria-label={`${symbol} ${intraday ? 'intraday' : 'daily'} ${drawnType === 'candles' ? 'candlestick' : 'line'} price history. Use the left and right arrow keys to read each bar, and plus or minus to zoom the range.`} onPointerLeave={event => { if (event.pointerType === 'mouse') setHover(null); }} onPointerMove={pointAt} onPointerDown={event => setAnnounce(pointAt(event))} onKeyDown={onChartKey}>
        <defs><linearGradient id={`price-fill-${symbol}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#4f7c58" stopOpacity=".16"/><stop offset="100%" stopColor="#4f7c58" stopOpacity="0"/></linearGradient></defs>
        {[0, 1, 2, 3].map(index => { const value = priceAtFraction(1 - index / 3, domain), y = priceY(value); return <g key={index}><line x1="0" y1={y} x2={PLOT_WIDTH} y2={y} className="price-action-gridline"/><text x="690" y={y + 3} className="price-action-axis-label">{money(value)}</text></g>; })}
        {refClose != null && <g className="price-action-prevclose"><line x1="0" y1={priceY(refClose)} x2={PLOT_WIDTH} y2={priceY(refClose)}/><text x="3" y={priceY(refClose) - 3}>Prev close {money(refClose)}</text></g>}
        {showVolume && <line x1="0" y1="210" x2={PLOT_WIDTH} y2="210" className="price-action-divider"/>}
        {showVolume && slice.map((item, index) => { const y = volumeY(item.volume || 0), color = item.open == null ? '#8b968d' : item.close >= item.open ? '#5f9b72' : '#c78073'; return <rect key={`volume-${item.date}-${index}`} x={getX(index) - candleWidth / 2} y={y} width={candleWidth} height={Math.max(0, VOLUME_BOTTOM - y)} fill={color} opacity=".35"/>; })}
        {drawnType === 'line' && <><polygon points={`0,${PRICE_BOTTOM} ${linePoints} ${PLOT_WIDTH},${PRICE_BOTTOM}`} fill={`url(#price-fill-${symbol})`}/><polyline points={linePoints} className="price-action-line"/></>}
        {drawnType === 'candles' && slice.map((item, index) => { const x = getX(index), open = item.open!, high = item.high!, low = item.low!, isUp = item.close >= open, color = isUp ? '#3d8657' : '#b85f57', yOpen = priceY(open), yClose = priceY(item.close); return <g key={`candle-${item.date}-${index}`}><line x1={x} y1={priceY(high)} x2={x} y2={priceY(low)} stroke={color} strokeWidth="1.1"/><rect x={x - candleWidth / 2} y={Math.min(yOpen, yClose)} width={candleWidth} height={Math.max(1.5, Math.abs(yClose - yOpen))} fill={color} stroke={color} rx=".7"/></g>; })}
        {comparePath && <path d={comparePath} className="price-action-compare"/>}
        {sma20Path && <path d={sma20Path} className="price-action-sma sma20"/>}{sma50Path && <path d={sma50Path} className="price-action-sma sma50"/>}{sma200Path && <path d={sma200Path} className="price-action-sma sma200"/>}
        {lower2Path && <path d={lower2Path} className="price-action-vwap-band vwap-band-2"/>}{upper2Path && <path d={upper2Path} className="price-action-vwap-band vwap-band-2"/>}
        {lower1Path && <path d={lower1Path} className="price-action-vwap-band vwap-band-1"/>}{upper1Path && <path d={upper1Path} className="price-action-vwap-band vwap-band-1"/>}
        {vwapPath && <path d={vwapPath} className="price-action-vwap"/>}
        {safeHover != null && <g><line x1={getX(safeHover)} y1="14" x2={getX(safeHover)} y2="260" className="price-action-crosshair"/><line x1="0" y1={priceY(slice[safeHover].close)} x2={PLOT_WIDTH} y2={priceY(slice[safeHover].close)} className="price-action-crosshair horizontal"/><circle cx={getX(safeHover)} cy={priceY(slice[safeHover].close)} r="4" className="price-action-dot"/></g>}
        {firstBar && <text x="0" y="273" className="price-action-date-label">{formatBarDate(firstBar.date, intraday, timeZone)}</text>}{lastBar && <text x={PLOT_WIDTH - 3} y="273" textAnchor="end" className="price-action-date-label">{formatBarDate(lastBar.date, intraday, timeZone)}</text>}
      </svg>
      <p className="sr-only" aria-live="polite">{readout}</p>
    </div> : <div className="price-action-empty"><TrendingUp size={24}/><strong>{loadingNow ? 'Loading price history…' : failed ? 'Price history could not load' : intraday ? 'Intraday bars are not available' : bars.length ? 'More price history is needed' : pricesConfigured ? 'No saved history for this company yet' : 'Price history is not connected'}</strong><p>{loadingNow ? 'Waiting for the monitor to return saved prices.' : failed ? 'The monitor did not answer, so nothing is shown. No prices are estimated or filled in.' : intraday ? 'Connect or check the selected Alpaca price feed for saved intraday minute bars.' : bars.length ? 'The chart needs at least two saved bars to show price movement.' : 'Your news, filings, financials and alerts work without market prices. No prices are estimated or filled in.'}</p>{failed && onRetry && <button type="button" className="button secondary" onClick={onRetry}>Try again</button>}{!failed && !loadingNow && onConnectPrices && <button type="button" className="button secondary" onClick={onConnectPrices}>{pricesConfigured ? 'Open market data settings' : 'Connect price data'}</button>}</div>}

    {slice.length > 0 && <details className="price-action-source-context">
      <summary>Saved source context in this chart range <span>{chartSources.length}</span></summary>
      <p>Ticker-linked news, issuer updates, SEC filings and dated earnings items saved between {firstDay} and {lastDay}. A mention or close timing does not establish company exposure or explain a price move; feed coverage may be incomplete.</p>
      {chartSources.length ? <div className="price-action-source-list">{chartSources.slice(0, 8).map(item => {
        const href = safeSourceUrl(item.url);
        const day = chartDay(item.occurs_at || item.published_at, timeZone);
        return <article key={item.id}><div><span>{sourceKind(item.kind)}</span><time dateTime={item.occurs_at || item.published_at}>{day}</time></div>
          {href ? <a href={href} target="_blank" rel="noreferrer">{item.title}<ExternalLink size={11}/></a> : <strong>{item.title}</strong>}
          <small>{item.source || 'Saved source'}</small>
        </article>;
      })}{chartSources.length > 8 && <small>Showing the 8 newest of {chartSources.length} saved items in this chart range.</small>}</div> : <small>No matching saved items fall inside this chart range.</small>}
    </details>}

    <footer className="price-action-footer">
      <div className="price-action-legend">{!intraday && showSMA20 && <span className="sma20"><i/>SMA 20: {money(s20[activeIdx] ?? undefined)}</span>}{!intraday && showSMA50 && <span className="sma50"><i/>SMA 50: {money(s50[activeIdx] ?? undefined)}</span>}{!intraday && showSMA200 && <span className="sma200"><i/>SMA 200: {money(s200[activeIdx] ?? undefined)}</span>}{intraday && showIntradayVwap && <span className="vwap"><i/>Session bar VWAP: {money(sessionVwap?.points[activeIdx]?.value)}</span>}{intraday && showVwapBands && <span className="vwap-band"><i/>±1σ: {money(sessionVwap?.points[activeIdx]?.lower1)}–{money(sessionVwap?.points[activeIdx]?.upper1)} · ±2σ: {money(sessionVwap?.points[activeIdx]?.lower2)}–{money(sessionVwap?.points[activeIdx]?.upper2)}</span>}</div>
      <small>{intraday ? `${minuteBars.length} saved minute bars from the newest saved session${session.day ? ` (${session.day}${session.day < dateKeyInTimeZone(new Date(), tz) ? ', not today' : ''})` : ''} · ${minuteBars[0]?.source || 'selected Alpaca feed'} · ${sessionVwap?.barCount || 0} regular-session bars from ${sessionVwap?.sessionDate || 'no completed session'}; VWAP uses HLC3 weighted by one-minute volume (bar estimate, not trade-by-trade). The dashed line marks the previous close.` : `${source} · saved daily bars; the dashed line marks the prior session’s close; month and year ranges use approximate trading-session counts. Price moves alone do not establish their cause.`}</small>
      {compareSymbol && !intraday && slice.length > 0 && <small className="chart-compare-note">{compareState === 'loading' ? `Loading saved ${compareSymbol} bars…` : compareState === 'error' ? `${compareSymbol} bars could not load, so nothing is drawn for it.` : compareDays > 0 ? `Dashed line: ${compareSymbol} saved daily closes, rescaled to start level with ${symbol} on the first day both have a bar. It shows relative movement only. Days without a ${compareSymbol} bar are left as gaps.` : `No saved ${compareSymbol} bars overlap this range, so nothing is drawn for it.`}</small>}
      {logScale && slice.length > 0 && <small>{domain.log ? 'Log scale: equal vertical distances are equal percentage moves.' : 'Log scale needs every shown price above zero, so the normal scale is shown.'}</small>}
      {drawnType === 'line' && chartType === 'candles' && slice.length > 0 && <small>Line view shown because complete OHLC fields are not available for every selected bar.</small>}
    </footer>
  </section>;
}
