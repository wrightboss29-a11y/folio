import { QuotePreviewTarget } from './CompanyQuotePreview';
import { useEffect, useRef, useState } from 'react';
import { marketPriceFeedInfo } from './marketPriceFeed';
import { quoteSessionKey } from './marketBreadth';
import type { Bar, Instrument } from './types';
import './price-desk.css';
import './session-sparkline.css';

const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
const marketDate = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit',
});
const marketTime = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York', month: 'short', day: 'numeric', hour: 'numeric',
  minute: '2-digit', second: '2-digit', timeZoneName: 'short',
});
type Quote = NonNullable<Instrument['market_quote']>;
const percent = (value: number | null) =>
  value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(2)}%`;

function quoteLabel(quote: Quote, clock: number) {
  const timestamp = Date.parse(quote.timestamp);
  const feed = marketPriceFeedInfo(quote.feed);
  if (!Number.isFinite(timestamp)) return feed.clockLabel;
  const age = clock - timestamp;
  const stale = age < -3000 || age > feed.freshnessMinutes * 60000;
  return `${feed.clockLabel} · ${marketTime.format(timestamp)}${stale ? ' · older snapshot' : ''}`;
}

// Adapted from the Antigravity quote flash. A feed switch or correction is
// not price movement, and the first observation establishes the baseline.
export function QuoteValue({ quote, fallback }: { quote?: Quote | null; fallback?: number | null }) {
  const previous = useRef<Quote | null>(null);
  const [flash, setFlash] = useState('');
  const close = quote?.close;
  const time = quote?.timestamp;
  const feed = quote?.feed;
  useEffect(() => {
    const old = previous.current;
    previous.current = quote ?? null;
    const observedAt = Date.parse(quote?.timestamp ?? '');
    const priorObservedAt = Date.parse(old?.timestamp ?? '');
    if (!quote || !old || quote.feed !== old.feed ||
        !Number.isFinite(observedAt) || !Number.isFinite(priorObservedAt) || observedAt <= priorObservedAt ||
        marketDate.format(observedAt) !== marketDate.format(priorObservedAt) ||
        quote.close === old.close) {
      setFlash('');
      return;
    }
    setFlash(quote.close > old.close ? 'quote-uptick' : 'quote-downtick');
    const timer = window.setTimeout(() => setFlash(''), 800);
    return () => window.clearTimeout(timer);
  }, [close, time, feed]);
  const value = close ?? fallback;
  return <strong className={flash}>{value == null ? '—' : usd.format(value)}</strong>;
}

export function PriceTape({ instruments, serverTime, onCompany, onConnect, moversOnly = false }: {
  instruments: Instrument[];
  serverTime: string;
  onCompany: (symbol: string) => void;
  onConnect: () => void;
  moversOnly?: boolean;
}) {
  const watched = instruments.filter(item => item.verified && item.status === 'watching');
  const priced = watched.filter(item => item.market_quote || item.quote);
  const clock = Date.parse(serverTime);
  const label = moversOnly ? 'Major price moves' : 'Latest prices';
  const sameSession = moversOnly ? priced.map(item => ({
    item,
    session: quoteSessionKey(item.market_quote?.timestamp || item.quote?.date || '', 'America/New_York'),
    move: item.indicators.daily_pct,
  })) : [];
  const latestSession = sameSession.map(row => row.session).sort().at(-1);
  const movers = sameSession.filter(row => row.session && row.session === latestSession && row.move != null && Number.isFinite(row.move))
    .sort((a,b) => Math.abs(b.move!) - Math.abs(a.move!)).slice(0,12).map(row => row.item);
  const displayed = moversOnly ? movers : priced;
  return <section className="price-tape" aria-label={label}>
    <div className="price-tape-heading"><strong>{label}</strong>
      {displayed.length > 0 && <small>{moversOnly ? latestSession : `${priced.length} of ${watched.length} tracked`}</small>}
    </div>
    {displayed.length ? <div className="price-tape-track" tabIndex={0} aria-label="Scrollable price list">
      {displayed.map(item => <QuotePreviewTarget key={item.symbol} instrument={item} onOpen={onCompany}>
        <span><b>{item.symbol}</b> <QuoteValue quote={item.market_quote} fallback={item.quote?.close}/>
          <span className={item.indicators.daily_pct == null ? '' : item.indicators.daily_pct >= 0 ? 'positive' : 'negative'}>
            {percent(item.indicators.daily_pct)}
          </span>
        </span>
        <small>{item.market_quote ? quoteLabel(item.market_quote, clock) : `Daily close · ${item.quote?.date}`}</small>
      </QuotePreviewTarget>)}
    </div> : <span className="price-tape-empty">{priced.length ? 'Waiting for comparable price moves.' : 'Waiting for market data.'}</span>}
    <button className="text-button price-tape-settings" onClick={onConnect}>{priced.length ? 'Price settings' : 'Connect prices'}</button>
  </section>;
}

function sessionSamples(bars: Bar[], quote: Quote) {
  const stamp = Date.parse(quote.timestamp);
  if (!Number.isFinite(stamp)) return [];
  const day = marketDate.format(stamp);
  const source = marketPriceFeedInfo(quote.feed).barSource;
  return bars
    .map(bar => ({ bar, at: Date.parse(bar.date) }))
    .filter(({ bar, at }) => Number.isFinite(at) && at + 60000 <= stamp &&
      marketDate.format(at) === day && bar.source === source &&
      Number.isFinite(bar.close) && bar.close > 0)
    .sort((a, b) => a.at - b.at);
}

function Sparkline({ samples }: { samples: ReturnType<typeof sessionSamples> }) {
  const points = samples.slice(-30);
  const none = <small className="session-sparkline-empty">No intraday data: fewer than two saved minute closes this session</small>;
  if (points.length < 2) return none;
  const min = Math.min(...points.map(point => point.bar.close));
  const max = Math.max(...points.map(point => point.bar.close));
  const first = points[0].at;
  const span = points[points.length - 1].at - first;
  if (span <= 0) return none;
  return <svg className="price-sparkline" viewBox="0 0 180 40" role="img" aria-label="Recent saved minute closes">
    <polyline fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" points={points
      .map(({ bar, at }) => `${2 + (at - first) * 176 / span},${max === min ? 20 : 38 - (bar.close - min) * 36 / (max - min)}`).join(' ')}/>
  </svg>;
}

function windowChange(samples: ReturnType<typeof sessionSamples>, quote: Quote, minutes: number) {
  const target = Date.parse(quote.timestamp) - minutes * 60000;
  const reference = [...samples].reverse().find(({ at }) => at + 60000 <= target);
  if (!reference || target - (reference.at + 60000) >= 60000) return null;
  return (quote.close / reference.bar.close - 1) * 100;
}

export function IntradayPriceContext({ instrument, bars, serverTime, onAlert }: {
  instrument: Instrument;
  bars: Bar[];
  serverTime: string;
  onAlert: () => void;
}) {
  const quote = instrument.market_quote;
  const samples = quote ? sessionSamples(bars, quote) : [];
  const weighted = samples.filter(({ bar }) => Number.isFinite(bar.volume) && bar.volume > 0);
  const volumes = weighted.reduce((sum, { bar }) => sum + bar.volume, 0);
  const mean = volumes ? weighted.reduce((sum, { bar }) => sum + bar.volume * bar.close, 0) / volumes : NaN;
  const average = Number.isFinite(mean) ? mean : null;
  // Adapted from Antigravity. Use this feed's completed minute closes and their
  // volumes so the bands describe the same sampled prices as the mean.
  const deviation = average != null && weighted.length >= 2
    ? Math.sqrt(weighted.reduce((sum, { bar }) => sum + bar.volume * (bar.close - average) ** 2, 0) / volumes)
    : NaN;
  const opening = quote?.open;
  const prior = quote?.previous_close;
  const high = quote?.high;
  const low = quote?.low;
  const range = quote && high != null && low != null && high > low && quote.close >= low && quote.close <= high
    ? (quote.close - low) / (high - low) * 100 : null;
  const gap = opening != null && opening > 0 && prior != null && prior > 0 ? (opening / prior - 1) * 100 : null;
  const trueRange = high != null && low != null && prior != null &&
    [high, low, prior].every(value => Number.isFinite(value) && value > 0) && high >= low
    ? Math.max(high - low, Math.abs(high - prior), Math.abs(low - prior))
    : null;
  return <section className="intraday-context" aria-label="Intraday price context">
    <div className="intraday-context-header">
      <div><span>Latest intraday price</span><QuoteValue key={instrument.symbol} quote={quote}/>
        <small>{quote ? quoteLabel(quote, Date.parse(serverTime)) : 'Waiting for a price snapshot'}</small>
      </div>
      <button className="button secondary" onClick={onAlert}>Set price alert</button>
    </div>
    {quote && <div className="intraday-context-data">
      <dl>
        <div><dt>Session range position</dt><dd>{range == null ? '—' : `${range.toFixed(0)}%`}</dd>
          {range != null && <meter aria-label="Session range position" max={100} value={range}/>}</div>
        <div><dt>Opening gap</dt><dd>{percent(gap)}</dd></div>
        <div><dt>Intraday true range</dt><dd>{trueRange == null ? '—' : usd.format(trueRange)}</dd>
          {trueRange != null && prior != null && <small>{(trueRange / prior * 100).toFixed(2)}% of prior close</small>}</div>
        <div><dt>Volume-weighted sampled close</dt><dd>{average == null ? '—' : usd.format(average)}</dd>
          {average != null && <small>{weighted.length} saved bars · partial-session estimate</small>}</div>
        {average != null && Number.isFinite(deviation) && <div><dt>Sampled price bands</dt>
          <dd>{usd.format(average - deviation)} to {usd.format(average + deviation)}</dd>
          <small>±1 standard deviation · ±2: {usd.format(average - 2 * deviation)} to {usd.format(average + 2 * deviation)}</small>
        </div>}
      </dl>
      <Sparkline samples={samples}/>
    </div>}
    {quote && <div className="intraday-window-moves" aria-label="Price change from saved minute bars">
      <span>Change from saved minute bars</span>
      {[1, 5, 15].map(minutes => <strong key={minutes}>{minutes}m {percent(windowChange(samples, quote, minutes))}</strong>)}
    </div>}
  </section>;
}
