import { QuotePreviewTarget } from './CompanyQuotePreview';
import { useEffect, useRef, useState } from 'react';
import { marketPriceFeedInfo } from './marketPriceFeed';
import TopOfBook from './TopOfBook';
import MarketSessionBadge from './MarketSessionBadge';
import AfterHoursMove from './AfterHoursMove';
import { quoteSessionKey } from './marketBreadth';
import { sessionBarVwap } from './intradayIndicators';
import type { Bar, Instrument, MarketSessionStatus } from './types';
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

export function PriceTape({ instruments, serverTime, marketSession, onCompany, onConnect, moversOnly = false }: {
  instruments: Instrument[];
  serverTime: string;
  marketSession?: MarketSessionStatus | null;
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
      <MarketSessionBadge marketSession={marketSession}/>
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

type MomentumTone = 'up' | 'down' | 'mixed' | 'quiet' | 'unavailable';
type MomentumReading = { label: string; detail: string; tone: MomentumTone };

function quoteIsFresh(quote: Quote, serverTime: string) {
  const timestamp = Date.parse(quote.timestamp);
  const now = Date.parse(serverTime);
  if (!Number.isFinite(timestamp) || !Number.isFinite(now)) return false;
  const age = now - timestamp;
  return age >= -3000 && age <= marketPriceFeedInfo(quote.feed).freshnessMinutes * 60000;
}

function shortHorizonMomentum(oneMinute: number | null, fiveMinutes: number | null, fifteenMinutes: number | null): MomentumReading {
  const detail = oneMinute == null || fiveMinutes == null
    ? 'Waiting for aligned, completed one-minute bars from the selected price feed.'
    : `1m ${percent(oneMinute)} · 5m ${percent(fiveMinutes)} (${percent(fiveMinutes / 5)} average per minute) · 15m ${percent(fifteenMinutes)}.`;
  if (oneMinute == null || fiveMinutes == null) {
    return { label: 'Not enough aligned bars', detail, tone: 'unavailable' };
  }

  // Small percent changes are treated as noise; the pace comparison is a descriptive heuristic.
  const quietOneMinutePct = 0.02;
  const quietFiveMinutePct = 0.06;
  const oneMagnitude = Math.abs(oneMinute);
  const fiveMagnitude = Math.abs(fiveMinutes);
  const oneDirection = Math.sign(oneMinute);
  const fiveDirection = Math.sign(fiveMinutes);
  if (oneMagnitude < quietOneMinutePct && fiveMagnitude < quietFiveMinutePct) {
    return { label: 'Quiet / mixed', detail, tone: 'quiet' };
  }
  if (fiveMagnitude >= quietFiveMinutePct && oneMagnitude >= quietOneMinutePct && oneDirection !== fiveDirection) {
    return {
      label: fiveDirection > 0 ? 'Short-term pullback' : 'Short-term bounce',
      detail,
      tone: 'mixed',
    };
  }
  if (fiveMagnitude >= quietFiveMinutePct && oneMagnitude < quietOneMinutePct) {
    return { label: fiveDirection > 0 ? 'Easing after an upward move' : 'Easing after a downward move', detail, tone: 'mixed' };
  }
  if (fiveMagnitude < quietFiveMinutePct) {
    return {
      label: oneDirection > 0 ? 'Brief upward move' : 'Brief downward move',
      detail,
      tone: oneDirection > 0 ? 'up' : 'down',
    };
  }

  const fiveMinuteAveragePerMinute = fiveMagnitude / 5;
  if (oneDirection === fiveDirection && oneMagnitude >= fiveMinuteAveragePerMinute * 1.5 + quietOneMinutePct) {
    return { label: oneDirection > 0 ? 'Quickening higher' : 'Quickening lower', detail, tone: oneDirection > 0 ? 'up' : 'down' };
  }
  if (oneDirection === fiveDirection && fiveMinuteAveragePerMinute > quietOneMinutePct && oneMagnitude <= fiveMinuteAveragePerMinute * 0.5) {
    return { label: oneDirection > 0 ? 'Easing higher' : 'Easing lower', detail, tone: 'mixed' };
  }
  return { label: 'Near recent pace', detail, tone: oneDirection > 0 ? 'up' : oneDirection < 0 ? 'down' : 'mixed' };
}

export function IntradayPriceContext({ instrument, bars, serverTime, marketSession, onAlert }: {
  instrument: Instrument;
  bars: Bar[];
  serverTime: string;
  marketSession?: MarketSessionStatus | null;
  onAlert: () => void;
}) {
  const quote = instrument.market_quote;
  const samples = quote ? sessionSamples(bars, quote) : [];
  const sessionVwap = sessionBarVwap(samples.map(({ bar }) => bar));
  const latestVwap = [...sessionVwap.points].reverse().find(point => point != null) || null;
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
  const minuteMoves = quote ? {
    one: windowChange(samples, quote, 1),
    five: windowChange(samples, quote, 5),
    fifteen: windowChange(samples, quote, 15),
  } : null;
  const momentum = !quote
    ? null
    : !quoteIsFresh(quote, serverTime)
      ? { label: 'Waiting for a fresh quote', detail: 'The latest snapshot is outside the selected feed freshness window.', tone: 'unavailable' as const }
      : shortHorizonMomentum(minuteMoves!.one, minuteMoves!.five, minuteMoves!.fifteen);
  return <section className="intraday-context" aria-label="Intraday price context">
    <div className="intraday-context-header">
      <div><span>Latest intraday price</span><QuoteValue key={instrument.symbol} quote={quote}/>
        <small>{quote ? quoteLabel(quote, Date.parse(serverTime)) : 'Waiting for a price snapshot'}</small>
      </div>
      <button className="button secondary" onClick={onAlert}>Set price alert</button>
    </div>
    <AfterHoursMove quote={quote} bars={bars} marketSession={marketSession} serverTime={serverTime}/>
    {quote && <div className="intraday-context-data">
      <dl>
        <div><dt>Session range position</dt><dd>{range == null ? '—' : `${range.toFixed(0)}%`}</dd>
          {range != null && <meter aria-label="Session range position" max={100} value={range}/>}</div>
        <div><dt>Opening gap</dt><dd>{percent(gap)}</dd></div>
        <div><dt>Intraday true range</dt><dd>{trueRange == null ? '—' : usd.format(trueRange)}</dd>
          {trueRange != null && prior != null && <small>{(trueRange / prior * 100).toFixed(2)}% of prior close</small>}</div>
        <div><dt>Regular-session bar VWAP</dt><dd>{latestVwap ? usd.format(latestVwap.value) : '—'}</dd>
          <small>{sessionVwap.barCount ? `${sessionVwap.barCount} saved one-minute bars · ${sessionVwap.sessionDate} ET · HLC3 × volume estimate` : 'No completed regular-session bars from the selected feed'}</small></div>
        {latestVwap && <div><dt>VWAP price bands</dt>
          <dd>{usd.format(latestVwap.lower1)} to {usd.format(latestVwap.upper1)}</dd>
          <small>±1 volume-weighted standard deviation · ±2: {usd.format(latestVwap.lower2)} to {usd.format(latestVwap.upper2)}</small>
        </div>}
      </dl>
      <TopOfBook quote={quote} showUnavailable/>
      <Sparkline samples={samples}/>
    </div>}
    {quote && <div className="intraday-window-moves" aria-label="Price change from saved minute bars">
      <span>Change from saved minute bars</span>
      {[{ label: '1m', value: minuteMoves!.one }, { label: '5m', value: minuteMoves!.five }, { label: '15m', value: minuteMoves!.fifteen }]
        .map(move => <strong key={move.label}>{move.label} {percent(move.value)}</strong>)}
    </div>}
    {momentum && <div className="intraday-momentum" data-tone={momentum.tone} aria-label="Short-term momentum context">
      <div><span>Short-term pace</span><strong>{momentum.label}</strong></div>
      <small>{momentum.detail} Compares the latest minute with the five-minute average; descriptive only, not a forecast.</small>
    </div>}
  </section>;
}
