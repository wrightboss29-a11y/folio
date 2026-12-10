import { Activity, ArrowDownRight, ArrowUpRight, Clock3, Wallet } from 'lucide-react';
import type { Instrument } from './types';
import { marketPriceFeed, marketPriceFeedInfo } from './marketPriceFeed';
import './portfolio-live-pnl.css';

type Summary = {
  positions: number;
  fresh: number;
  value: number | null;
  move: number | null;
  movePositions: number;
  unrealized: number | null;
  unrealizedPct: number | null;
  costPositions: number;
  latest: { timestamp: string; feed: string } | null;
};

function freshPositionSummary(instruments: Instrument[]): Summary {
  const held = instruments.filter(item => item.position && Number.isFinite(item.position.quantity) && item.position.quantity > 0);
  let fresh = 0;
  let value = 0;
  let move = 0;
  let movePositions = 0;
  let unrealized = 0;
  let costBasis = 0;
  let costPositions = 0;
  let latest: Summary['latest'] = null;

  for (const item of held) {
    const position = item.position;
    const quote = item.market_quote;
    if (!position || !quote || !Number.isFinite(quote.close) || quote.close <= 0) continue;
    const timestamp = Date.parse(quote.timestamp);
    const age = Date.now() - timestamp;
    const feed = marketPriceFeed(quote.feed);
    if (!Number.isFinite(timestamp) || age < -2 * 60_000 || age > marketPriceFeedInfo(feed).freshnessMinutes * 60_000) continue;

    fresh += 1;
    value += position.quantity * quote.close;
    if (quote.previous_close !== null && Number.isFinite(quote.previous_close) && quote.previous_close > 0) {
      move += position.quantity * (quote.close - quote.previous_close);
      movePositions += 1;
    }
    if (Number.isFinite(position.avg_cost) && position.avg_cost > 0) {
      unrealized += position.quantity * (quote.close - position.avg_cost);
      costBasis += position.quantity * position.avg_cost;
      costPositions += 1;
    }
    if (!latest || timestamp > Date.parse(latest.timestamp)) latest = { timestamp: quote.timestamp, feed };
  }

  return {
    positions: held.length,
    fresh,
    value: fresh ? value : null,
    move: movePositions ? move : null,
    movePositions,
    unrealized: costPositions ? unrealized : null,
    unrealizedPct: costBasis > 0 ? unrealized / costBasis * 100 : null,
    costPositions,
    latest,
  };
}

function usd(value: number | null) {
  return value == null || !Number.isFinite(value)
    ? '—'
    : new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 }).format(value);
}

function Metric({ icon: Icon, label, value, detail, positive }: {
  icon: typeof Wallet;
  label: string;
  value: string;
  detail: string;
  positive?: boolean;
}) {
  return <div className="stat-card">
    <div><span>{label}</span><Icon size={17}/></div>
    <strong className={positive === undefined ? '' : positive ? 'positive' : 'negative'}>{value}</strong>
    <p>{positive !== undefined && (positive ? <ArrowUpRight size={13}/> : <ArrowDownRight size={13}/>)}{detail}</p>
  </div>;
}

export default function PortfolioLivePnl({ instruments, streamActive, onConnect }: {
  instruments: Instrument[];
  streamActive: boolean;
  onConnect: () => void;
}) {
  const summary = freshPositionSummary(instruments);
  if (!summary.positions) return null;
  const latestFeed = summary.latest ? marketPriceFeedInfo(summary.latest.feed) : null;
  const latestTime = summary.latest
    ? new Date(summary.latest.timestamp).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
    : null;

  return <section className="panel" aria-labelledby="portfolio-fresh-pnl-title">
    <div className="panel-heading">
      <div><h2 id="portfolio-fresh-pnl-title">Fresh portfolio P/L</h2><p>Updates automatically from fresh provider quotes.</p></div>
      {summary.fresh < summary.positions && <button className="text-button" onClick={onConnect}>Market data settings</button>}
    </div>
    <div className="stats-grid portfolio-live-grid">
      <Metric icon={Wallet} label="Fresh position value" value={usd(summary.value)}
        detail={`${summary.fresh} of ${summary.positions} positions with fresh quotes`}/>
      <Metric icon={Activity} label="Move vs previous close" value={usd(summary.move)}
        detail={`${summary.movePositions} positions with a fresh previous close`}
        positive={summary.move == null ? undefined : summary.move >= 0}/>
      <Metric icon={ArrowUpRight} label="Unrealized P/L" value={usd(summary.unrealized)}
        detail={summary.unrealizedPct == null
          ? `${summary.costPositions} positions with entered average cost`
          : `${summary.costPositions} positions · ${summary.unrealizedPct >= 0 ? '+' : ''}${summary.unrealizedPct.toFixed(2)}%`}
        positive={summary.unrealized == null ? undefined : summary.unrealized >= 0}/>
      <Metric icon={Clock3} label="Fresh quote coverage" value={`${summary.fresh}/${summary.positions}`}
        detail={streamActive ? 'Alpaca stream connected' : 'Provider snapshots · auto-refresh'}/>
    </div>
    <p className="form-note portfolio-live-note">
      Fresh quotes only. Partial totals exclude stale or unpriced positions; move uses previous close, and unrealized P/L uses entered average cost.
      {latestFeed && latestTime ? ` Latest quote: ${latestFeed.clockLabel} · ${latestTime}.` : ''} Excludes fees, dividends, and taxes.
    </p>
  </section>;
}
