import { useMemo } from 'react';
import { Activity } from 'lucide-react';
import type { Instrument, Source } from './types';
import { marketPriceFeedInfo, type MarketPriceFeed } from './marketPriceFeed';
import { FreshnessChip } from './Timestamp';
import './market-data-status.css';

const RECENT_TRADE_MS = 15 * 60 * 1000;
const FUTURE_SKEW_MS = 60 * 1000;

function checkedAt(value: string | null | undefined) {
  if (!value) return 'Not checked yet';
  const date = new Date(value);
  return Number.isFinite(date.getTime())
    ? date.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
    : 'Check time unavailable';
}

function stateFor(configured: boolean, source?: Source, now = Date.now()) {
  if (!configured) return { label: 'Setup needed', tone: 'amber' };
  if (source?.status === 'error') return { label: 'Needs attention', tone: 'red' };
  if (source?.status === 'partial') return { label: 'Partial coverage', tone: 'amber' };
  if (!source || source.status === 'setup' || !source.last_success) return { label: 'Waiting for first check', tone: 'amber' };
  const checked = Date.parse(source.last_success);
  if (!Number.isFinite(checked) || checked > now + FUTURE_SKEW_MS || now - checked > 5 * 60 * 1000) {
    return { label: 'Check is stale', tone: 'amber' };
  }
  return source.status === 'ok'
    ? { label: 'Connected', tone: 'green' }
    : { label: source.status, tone: 'amber' };
}

export default function MarketDataStatus({ configured, massiveDelayedSupported, feed, instruments, sources }: {
  configured: boolean;
  massiveDelayedSupported: boolean;
  feed: MarketPriceFeed;
  instruments: Instrument[];
  sources: Source[];
}) {
  const source = sources.find(item => item.id === (feed === 'massive_delayed' ? 'massive-snapshot' : 'alpaca'));
  const status = stateFor(configured, source);
  const coverage = useMemo(() => {
    const now = Date.now();
    const active = instruments.filter(item => item.verified && item.status === 'watching');
    const usable: Instrument[] = [];
    const recent: Instrument[] = [];
    const stale: Instrument[] = [];
    const missing: Instrument[] = [];
    for (const instrument of active) {
      const quote = instrument.market_quote;
      const price = Number(quote?.close);
      const timestamp = quote?.timestamp ? Date.parse(quote.timestamp) : NaN;
      if (!Number.isFinite(price) || price <= 0 || !Number.isFinite(timestamp) || timestamp > now + FUTURE_SKEW_MS) {
        missing.push(instrument);
      } else if (now - timestamp <= (quote?.feed === 'delayed_sip' || quote?.feed === 'massive_delayed' ? 20 * 60 * 1000 : RECENT_TRADE_MS)) {
        usable.push(instrument);
        recent.push(instrument);
      } else {
        usable.push(instrument);
        stale.push(instrument);
      }
    }
    const holdings = active.filter(item => Boolean(item.position));
    const usableSymbols = new Set(usable.map(item => item.symbol));
    const recentSymbols = new Set(recent.map(item => item.symbol));
    return {
      active: active.length,
      recent,
      stale,
      missing,
      daily: active.filter(item => Boolean(item.daily_quote?.date)).length,
      holdings: holdings.length,
      holdingsWithQuotes: holdings.filter(item => usableSymbols.has(item.symbol)).length,
      holdingsRecent: holdings.filter(item => recentSymbols.has(item.symbol)).length,
    };
  }, [instruments]);

  const info = marketPriceFeedInfo(feed);
  const feedName = feed === 'delayed_sip' ? 'Alpaca SIP · 16+ minute delay'
    : feed === 'massive_delayed' ? 'Massive · 15-minute delay'
      : feed === 'sip' ? 'Alpaca SIP · real time'
        : 'Alpaca IEX · real time';
  const interval = feed === 'delayed_sip' || feed === 'massive_delayed' ? 'about once a minute' : 'about every 15 seconds';

  return <section className="panel settings-panel market-data-status">
    <div className="panel-heading">
      <div>
        <h2><Activity size={18}/>{info.statusHeading}</h2>
        <p>{configured
          ? `Folio checks confirmed names ${interval} while the monitor runs.`
          : 'Connect a price source to fill price charts and price-based signals. News and filings work without it.'}</p>
      </div>
      <span className={`tag ${status.tone}`}>{status.label}</span>
    </div>
    <div className="settings-body">
      <div className="market-data-summary"><span>Selected source</span><strong>{feedName}</strong></div>
      <div className="market-data-metrics" aria-label="Price data coverage">
        <div><strong>{coverage.recent.length}/{coverage.active}</strong><span>Fresh now</span></div>
        <div><strong>{coverage.stale.length}</strong><span>Older quotes</span></div>
        <div><strong>{coverage.missing.length}</strong><span>Missing quotes</span></div>
        <div><strong>{coverage.daily}/{coverage.active}</strong><span>Daily history</span></div>
      </div>
      <p className="market-data-last-check">Last successful check: {checkedAt(source?.last_success)} {source?.last_success && <FreshnessChip value={source.last_success} label="" freshMs={5 * 60 * 1000} source={source.label}/>}</p>
      {coverage.holdings > 0 && <p className="form-note">Entered holdings: {coverage.holdingsWithQuotes}/{coverage.holdings} have a saved quote; {coverage.holdingsRecent}/{coverage.holdings} have a fresh one.</p>}
      {!configured && <div className="market-data-connect-note"><div><strong>No price source connected</strong><span>Use the setup below when you are ready. Folio only reads prices; it does not place trades.</span></div><a href="#market-price-setup">Go to price setup <span aria-hidden="true">↓</span></a></div>}
      {source?.message && <p className="form-note" role={source.status === 'error' ? 'alert' : 'status'}>{source.message}</p>}
      {coverage.stale.length > 0 && <details><summary>Older observations ({coverage.stale.length})</summary><p>{coverage.stale.map(item => item.symbol).join(', ')}</p></details>}
      {coverage.missing.length > 0 && <details><summary>Names without a usable price ({coverage.missing.length})</summary><p>{coverage.missing.map(item => item.symbol).join(', ')}</p></details>}
      <details className="market-data-about">
        <summary>How these prices work</summary>
        <div>
          <p>{info.statusDescription} Quotes keep their provider and timestamp. Missing prices are never filled in.</p>
          <p>Paper Only Alpaca accounts are limited to live IEX. Historical SIP may be available with an eligible account; Folio requests it at least 16 minutes late. {massiveDelayedSupported ? 'Massive delayed snapshots require a plan that includes snapshots.' : 'Massive delayed snapshots are not available in this monitor version.'}</p>
        </div>
      </details>
    </div>
  </section>;
}
