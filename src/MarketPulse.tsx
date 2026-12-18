import { Activity, ArrowDownRight, ArrowUpRight, Database, Gauge, TrendingUp } from 'lucide-react';
import type { Instrument } from './types';
import { buildGroupTrendMap, isFreshMarketSnapshot, quoteSessionKey, type Breadth } from './marketBreadth';
import { marketPriceFeedInfo, type MarketPriceFeed } from './marketPriceFeed';
import './market-pulse.css';
import MarketHeatmap from './LazyMarketHeatmap';

type PulseReading = { title: string; value: string; detail: string; tone?: 'positive' | 'negative' | 'neutral'; icon: typeof Activity };
function percent(value: number | null) { return value == null ? '—' : `${value > 0 ? '+' : ''}${value.toFixed(1)}%`; }
function BreadthCell({ item, label }: { item: Breadth; label: string }) {
  return <div className="breadth-cell" aria-label={`${label}: ${item.percent == null ? 'no history' : `${item.percent.toFixed(0)} percent above, ${item.above} of ${item.covered}`}`}>
    <div><strong>{item.percent == null ? '—' : `${item.percent.toFixed(0)}%`}</strong><small>{item.above}/{item.covered}</small></div>
    <span className="breadth-bar"><i style={{ width: `${item.percent ?? 0}%` }}/></span>
  </div>;
}

function buildReadings(instruments: Instrument[], timeZone: string, now = Date.now()): { date: string | null; isLive: boolean; liveCount: number; liveAsOf: string | null; lastQuoteAt: string | null; feed:MarketPriceFeed; available: number; readings: PulseReading[] } {
  const tracked = instruments.filter(i => i.status === 'watching' && i.verified);
  const quoted = tracked.filter(i => i.quote?.date);
  const date = quoted.map(i => quoteSessionKey(i.quote!.date, timeZone)).sort().at(-1) || null;
  const session = date ? quoted.filter(i => quoteSessionKey(i.quote!.date, timeZone) === date) : [];
  const today = quoteSessionKey(new Date(now).toISOString(), timeZone);
  const liveQuotes=session.flatMap(i=>{const quote=i.market_quote,stamp=quote?.timestamp,parsed=stamp?Date.parse(stamp):NaN,feed=quote?.feed||'iex';return stamp&&Number.isFinite(parsed)&&parsed<=now&&isFreshMarketSnapshot(stamp,timeZone,now,feed)&&quoteSessionKey(stamp,timeZone)===today?[{stamp,parsed,feed}]:[];}).sort((a,b)=>b.parsed-a.parsed);
  const savedQuotes=session.flatMap(i=>{const stamp=i.market_quote?.timestamp,parsed=stamp?Date.parse(stamp):NaN;return stamp&&Number.isFinite(parsed)&&parsed<=now?[{stamp,parsed,feed:i.market_quote?.feed||'iex'}]:[];}).sort((a,b)=>b.parsed-a.parsed);
  const isLive = liveQuotes.length>0;
  const feed:MarketPriceFeed=liveQuotes[0]?.feed||savedQuotes[0]?.feed||'iex';
  const dailyCovered = session.filter(i => i.indicators.daily_pct != null);
  const up = dailyCovered.filter(i => i.indicators.daily_pct! > 0).length;
  const down = dailyCovered.filter(i => i.indicators.daily_pct! < 0).length;
  const unchanged = dailyCovered.filter(i => i.indicators.daily_pct === 0).length;
  const fullYear = quoted.filter(i => i.indicators.vs_sma252_pct != null);
  const above = fullYear.filter(i => i.indicators.vs_sma252_pct! > 0).length;
  const below = fullYear.filter(i => i.indicators.vs_sma252_pct! < 0).length;
  const rsiCovered = session.filter(i => i.indicators.rsi14 != null);
  const rsiExtreme = rsiCovered.filter(i => i.indicators.rsi14! >= 70 || i.indicators.rsi14! <= 30);
  const largeMoves = session.filter(i => Math.abs(i.indicators.daily_pct ?? 0) >= 5);
  const readings: PulseReading[] = [
    { title: 'Latest session', value: date ? `${up} up · ${down} down` : 'Waiting for prices', detail: date ? `${dailyCovered.length} with prior close · ${unchanged} unchanged` : 'No completed daily closes connected', tone: up > down ? 'positive' : down > up ? 'negative' : 'neutral', icon: up > down ? ArrowUpRight : down > up ? ArrowDownRight : Activity },
    { title: '52-week average', value: fullYear.length ? `${above} above · ${below} below` : 'Building history', detail: fullYear.length ? `${fullYear.length} of ${tracked.length} names have 252 sessions` : `${quoted.length} priced · 252 sessions needed`, tone: above > below ? 'positive' : below > above ? 'negative' : 'neutral', icon: TrendingUp },
    { title: 'RSI outliers', value: rsiCovered.length ? `${rsiExtreme.length} outside 30–70` : 'Building history', detail: `${rsiExtreme.filter(i => i.indicators.rsi14! >= 70).length} above 70 · ${rsiExtreme.filter(i => i.indicators.rsi14! <= 30).length} below 30`, tone: rsiExtreme.length ? 'neutral' : 'positive', icon: Gauge },
    { title: 'Moves of 5% or more', value: `${largeMoves.length} names`, detail: largeMoves.length ? [...largeMoves].sort((a, b) => Math.abs(b.indicators.daily_pct!) - Math.abs(a.indicators.daily_pct!)).slice(0, 3).map(i => `${i.symbol} ${i.indicators.daily_pct! > 0 ? '+' : ''}${i.indicators.daily_pct!.toFixed(1)}%`).join(' · ') + (largeMoves.length > 3 ? ` · +${largeMoves.length - 3} more` : '') : date ? 'No tracked names crossed 5%' : 'Waiting for daily closes', tone: 'neutral', icon: Activity },
  ];
  return { date, isLive, liveCount:liveQuotes.length, liveAsOf:liveQuotes[0]?.stamp||null, lastQuoteAt:savedQuotes[0]?.stamp||null, feed, available: tracked.length, readings };
}

export default function MarketPulse({ instruments, timeZone, onConnect, onCompany }: { instruments: Instrument[]; timeZone: string; onConnect: () => void; onCompany:(symbol:string)=>void }) {
  const pulse = buildReadings(instruments, timeZone);
  const feedInfo=marketPriceFeedInfo(pulse.feed);
  const groupTrends = buildGroupTrendMap(instruments);
  const hasGroupData = groupTrends.some(group => group.above50.covered || group.above252.covered || group.medianReturn5 != null || group.medianReturn21 != null);
  const hasPrices = pulse.date !== null;
  return <section className="market-pulse" aria-label="Your tracked market pulse">
    <header className="market-pulse-header">
      <div><span className="eyebrow">YOUR TRACKED UNIVERSE</span><h2>Market pulse</h2><p>{pulse.isLive ? `${feedInfo.snapshotSummary} with completed daily bars as a fallback.` : pulse.lastQuoteAt ? `The most recent ${feedInfo.shortName} observation is outside its freshness window; it is shown as saved data, not current-session coverage.` : 'Completed daily closes across confirmed names.'} These readings describe your watchlist, not the whole market.</p></div>
      {hasPrices ? <span className="pulse-asof"><i/>{pulse.isLive ? `${feedInfo.clockLabel} · ${pulse.liveCount} fresh · ${new Date(pulse.liveAsOf!).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone:timeZone })}` : pulse.lastQuoteAt ? `Last ${feedInfo.shortName} · ${new Date(pulse.lastQuoteAt).toLocaleString('en-US', { month:'short', day:'numeric', hour:'numeric', minute:'2-digit', timeZone })}` : `Latest close · ${new Date(pulse.date! + 'T12:00:00Z').toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })}`}</span> : <button className="button secondary" onClick={onConnect}><Database size={14}/>Connect daily prices</button>}
    </header>
    {!hasPrices && <p className="pulse-no-data">Company filings and issuer news remain active. Price-based indicators appear after an end-of-day data source is connected.</p>}
    <div className="pulse-grid">{pulse.readings.map(({ title, value, detail, tone = 'neutral', icon: Icon }) => <article className="pulse-card" key={title}><div className="pulse-card-top"><span>{title}</span><Icon size={16}/></div><strong className={tone}>{value}</strong><small>{detail}</small></article>)}</div>
    <section className="group-trend-map" aria-label="Trend breadth by tracked group">
      <header><div><h3>Group trend map</h3><p>Where strength is concentrated across your investing themes.</p></div><span>Groups can overlap</span></header>
      {hasGroupData ? <div className="group-trend-scroll ux-scroll" role="region" aria-label="Group trend map, scrollable" tabIndex={0}><table><thead><tr><th>Tracked group</th><th>Above 50-day average</th><th>Above 52-week average</th><th>Median 5-session return</th><th>Median 1-month return</th><th>Median 20-day volatility</th></tr></thead><tbody>{groupTrends.map(group => <tr key={group.group}><th scope="row"><strong>{group.group}</strong><small>{group.names} confirmed names</small></th><td><BreadthCell item={group.above50} label={`${group.group} above 50-day average`}/></td><td><BreadthCell item={group.above252} label={`${group.group} above 52-week average`}/></td><td className={group.medianReturn5 == null ? '' : group.medianReturn5 >= 0 ? 'positive' : 'negative'}>{percent(group.medianReturn5)}</td><td className={group.medianReturn21 == null ? '' : group.medianReturn21 >= 0 ? 'positive' : 'negative'}>{percent(group.medianReturn21)}</td><td>{percent(group.medianVolatility20)}</td></tr>)}</tbody></table></div> : <p className="group-trend-empty">Connect daily price history to see coverage-aware group breadth and trend readings.</p>}
      <small className="group-trend-note">Breadth counts only names with enough history for each average. Returns and volatility are medians of available observations; the 5-session return needs six daily closes. This is your personal universe, not market-wide breadth.</small>
    </section>
    <MarketHeatmap instruments={instruments} onCompany={onCompany} defaultOpen showSessionCharts/>
    <footer className="pulse-foot"><span>{pulse.available} confirmed tracked instruments</span><span>{pulse.isLive ? feedInfo.pulseFooter : pulse.lastQuoteAt ? 'Older quotes are labeled as saved observations; moves alone do not explain their cause.' : 'Technical signals use completed consolidated daily bars; moves alone do not explain their cause.'}</span></footer>
  </section>;
}
