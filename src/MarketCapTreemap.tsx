import { useEffect, useMemo, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { request } from './api';
import { QuotePreviewTarget } from './CompanyQuotePreview';
import { marketPriceFeedInfo, type MarketPriceFeed } from './marketPriceFeed';
import { squarifyMarketCaps } from './marketCapTreemapLayout';
import type { Instrument } from './types';
import './market-screen.css';
import './market-screen-compact.css';

type MarketCapItem = {
  symbol: string; name: string; groups: string[]; market_cap_estimate: number;
  shares_outstanding: number; shares_as_of: string; shares_filed: string; shares_form: string;
  shares_age_days: number; shares_source_url: string; price: number; price_as_of: string;
  price_source: string; price_basis: string; price_age_days: number;
  quote_age_minutes: number | null; quote_fresh: boolean; daily_change_pct: number | null;
};
type MarketCapData = {
  as_of: string; feed: MarketPriceFeed; tracked_verified: number; eligible_issuers: number;
  included: number; max_symbols: number; max_share_age_days: number; max_price_age_days: number;
  excluded: Record<string, number>; items: MarketCapItem[]; note: string;
};

function eastern(value: string | null | undefined) {
  if (!value) return 'time unavailable';
  const date = new Date(value);
  return Number.isFinite(date.getTime()) ? date.toLocaleString('en-US', {
    timeZone: 'America/New_York', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
  }) + ' ET' : 'time unavailable';
}

function compactMoney(value: number) {
  if (!Number.isFinite(value) || value <= 0) return '—';
  const amount = value >= 1e12 ? value / 1e12 : value / 1e9;
  return `$${amount.toFixed(amount >= 100 ? 0 : amount >= 10 ? 1 : 2)}${value >= 1e12 ? 'T' : 'B'}`;
}

function preciseMoney(value: number) {
  return Number.isFinite(value) ? value.toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 }) : '—';
}

export default function MarketCapTreemap({ instruments, onCompany }: {
  instruments: Instrument[]; onCompany: (symbol: string) => void;
}) {
  const [data, setData] = useState<MarketCapData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const [query, setQuery] = useState('');
  const [group, setGroup] = useState('');

  useEffect(() => {
    let active = true, busy = false;
    const load = async () => {
      if (busy) return;
      busy = true;
      setLoading(true); setError('');
      try {
        const next = await request<MarketCapData>('/api/market-screen/treemap');
        if (!Array.isArray(next.items) || !Number.isFinite(next.included)) throw new Error('The monitor returned an invalid market-cap estimate.');
        if (active) setData(next);
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : 'Market-cap map is unavailable.');
      } finally { busy = false; if (active) setLoading(false); }
    };
    void load();
    const timer = globalThis.setInterval(() => { if (!document.hidden) void load(); }, 300000);
    const visible = () => { if (!document.hidden) void load(); };
    document.addEventListener('visibilitychange', visible);
    return () => { active = false; globalThis.clearInterval(timer); document.removeEventListener('visibilitychange', visible); };
  }, [revision]);

  const groups = useMemo(() => [...new Set((data?.items || []).flatMap(item => item.groups))].sort(), [data]);
  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    return (data?.items || []).filter(item => (!group || item.groups.includes(group))
      && (!term || item.symbol.toLowerCase().includes(term) || item.name.toLowerCase().includes(term)));
  }, [data, group, query]);
  const rectangles = useMemo(() => squarifyMarketCaps(filtered.map(item => ({ symbol: item.symbol, value: item.market_cap_estimate }))), [filtered]);
  const itemMap = useMemo(() => new Map(filtered.map(item => [item.symbol, item])), [filtered]);
  const instrumentMap = useMemo(() => new Map(instruments.map(item => [item.symbol, item])), [instruments]);
  const feedInfo = data ? marketPriceFeedInfo(data.feed) : null;
  const exclusionCount = Object.values(data?.excluded || {}).reduce((sum, count) => sum + count, 0);

  return <section className={`market-screen-capmap${data && !data.items.length ? ' is-empty' : ''}`} aria-label="Estimated market-cap treemap">
    <header><div><h2>Market-cap map</h2><p>Tile area represents estimated company value; color shows the saved daily price change.</p></div>
      <button type="button" onClick={() => setRevision(value => value + 1)} disabled={loading}><RefreshCw size={14} className={loading ? 'spin' : ''}/>{loading ? 'Updating…' : 'Refresh map'}</button>
    </header>
    <div className="market-cap-controls"><label>Find company<input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Ticker or company"/></label>
      <label>Tracked group<select value={group} onChange={event => setGroup(event.target.value)}><option value="">All groups</option>{groups.map(value => <option key={value}>{value}</option>)}</select></label>
      {(query || group) && <button type="button" onClick={() => { setQuery(''); setGroup(''); }}>Reset filters</button>}
    </div>
    <div className="market-cap-meta" aria-live="polite"><span>{data ? `${filtered.length} shown · ${data.included} with eligible estimates` : 'Loading saved estimates…'}</span>
      <span>{feedInfo?.clockLabel || 'Selected saved-price feed'}{data?.as_of ? ` · map checked ${eastern(data.as_of)}` : ''}</span>
      <span>{data ? `${exclusionCount} excluded for missing or stale SEC shares or saved prices` : 'SEC CompanyFacts and saved prices required'}</span></div>
    {error && <p className="market-cap-error" role="status">{error}{data ? ' · showing the last saved map' : ''}</p>}
    {rectangles.length ? <div className="market-cap-canvas" aria-label={`Market-cap tiles for ${filtered.length} tracked companies`}>
      {rectangles.map(rect => {
        const item = itemMap.get(rect.symbol);
        if (!item) return null;
        const change = item.daily_change_pct;
        const staleQuote = item.price_basis === 'saved quote' && !item.quote_fresh;
        const tone = staleQuote ? 'stale' : change == null ? 'neutral' : change > 0.05 ? 'up' : change < -0.05 ? 'down' : 'flat';
        const label = `${item.symbol} · ${item.name}; estimated value ${preciseMoney(item.market_cap_estimate)}; daily change ${change == null ? 'unavailable' : `${change.toFixed(2)}%`}; price ${preciseMoney(item.price)} from ${item.price_source}, ${eastern(item.price_as_of)}${staleQuote ? ', saved quote is stale for the selected feed' : ''}; shares ${item.shares_outstanding.toLocaleString()} reported ${item.shares_as_of}; ${item.shares_source_url || 'SEC filing link unavailable'}`;
        const style = { left: `${rect.x / 10}%`, top: `${rect.y / 5.6}%`, width: `${rect.width / 10}%`, height: `${rect.height / 5.6}%` };
        const content = <><strong>{item.symbol}</strong><span>{compactMoney(item.market_cap_estimate)}</span>{rect.width >= 110 && rect.height >= 62 && <small>{staleQuote ? 'Stale saved quote' : change == null ? 'Change n/a' : `${change >= 0 ? '+' : ''}${change.toFixed(2)}%`}</small>}</>;
        const instrument = instrumentMap.get(item.symbol);
        return instrument ? <QuotePreviewTarget key={item.symbol} instrument={instrument} onOpen={onCompany} className={`market-cap-tile ${tone}`} title={label} label={label} style={style}>
          {content}
        </QuotePreviewTarget> : <button key={item.symbol} type="button" className={`market-cap-tile ${tone}`} style={style} title={label} aria-label={label} onClick={() => onCompany(item.symbol)}>{content}</button>;
      })}
    </div> : !loading && <p className="market-cap-empty">{data?.items.length ? 'No companies match these filters.' : 'No current market-cap estimates yet. Folio needs a recent SEC-reported shares count and a saved price for an eligible tracked issuer.'}</p>}
    <div className="market-cap-legend"><span><i className="up"/>Up</span><span><i className="flat"/>Little change</span><span><i className="down"/>Down</span><span><i className="neutral"/>Change unavailable</span><span><i className="stale"/>Stale quote</span></div>
    <details className="market-cap-method"><summary>How the estimates are calculated</summary><p>{data?.note || 'Folio multiplies the latest eligible SEC-reported common shares outstanding by the latest saved price.'}</p>
      {data?.items.slice(0, 12).map(item => <span key={item.symbol}>{item.symbol}: {item.shares_form || 'SEC filing'} dated {item.shares_as_of}, {item.price_basis} dated {item.price_as_of}{item.shares_source_url ? <> · <a href={item.shares_source_url} target="_blank" rel="noreferrer">SEC filing</a></> : null}</span>)}
      <small>Tiles are approximate and can be incomplete for issuers with multiple share classes. Data updates with Folio’s saved market prices and daily SEC facts refresh, not by querying a live market-cap service.</small>
    </details>
  </section>;
}
