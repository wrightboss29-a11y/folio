import { useEffect, useState } from 'react';
import { Activity, RefreshCw, ShieldAlert } from 'lucide-react';
import { request } from './api';
import './portfolio-historical-risk.css';

type RiskCoverage = { symbol: string; bar_count: number; latest_bar_date: string | null; sources: string[] };
type RiskSummary = {
  status: 'no_positions' | 'incomplete_coverage' | 'calendar_unavailable' | 'insufficient_history' | 'ready';
  confidence_level_pct: number;
  lookback_sessions: number;
  minimum_intervals: number;
  holding_count: number;
  covered_holding_count: number;
  missing_symbols: string[];
  coverage: RiskCoverage[];
  observations: number;
  coverage_pct: number;
  first_interval_from: string | null;
  last_interval_to: string | null;
  common_as_of: string | null;
  latest_common_value: number | null;
  var_1d_pct: number | null;
  var_1d_value: number | null;
  expected_shortfall_pct: number | null;
  expected_shortfall_value: number | null;
  annualized_volatility_pct: number | null;
  worst_day_pct: number | null;
  worst_day_from: string | null;
  worst_day_to: string | null;
  worst_day_contributors?: {symbol:string;change_value:number;contribution_pct:number}[];
  max_drawdown_pct: number | null;
  low_sample: boolean;
};

const dollars = (value: number | null) => value == null
  ? '—'
  : new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(value);
const pct = (value: number | null) => value == null ? '—' : `${value.toFixed(2)}%`;

function statusMessage(data: RiskSummary) {
  if (data.status === 'no_positions') return 'Enter a confirmed holding to calculate portfolio-level history.';
  if (data.status === 'calendar_unavailable') return 'Folio cannot verify XNYS session dates, so it will not label saved prices as one-day returns.';
  if (data.status === 'incomplete_coverage') {
    return data.missing_symbols.length
      ? `Daily price history is missing for ${data.missing_symbols.join(', ')}. Folio requires every current holding to be represented.`
      : 'Folio could not find shared daily close dates across all current holdings.';
  }
  if (data.status === 'insufficient_history') return `Only ${data.observations} adjacent shared sessions are available; at least ${data.minimum_intervals} are needed.`;
  return '';
}

export default function PortfolioHistoricalRisk({ revision }: { revision: number }) {
  const [summary, setSummary] = useState<RiskSummary | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    request<RiskSummary>('/api/portfolio/historical-risk').then(value => {
      if (active) setSummary(value);
    }).catch(() => {
      if (active) setError('The connected monitor could not calculate historical portfolio risk. Update the existing Folio monitor if this endpoint is unavailable.');
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [revision, reload]);

  const ready = summary?.status === 'ready';
  return <section className="portfolio-historical-risk panel" aria-label="Historical portfolio risk">
    <header className="portfolio-risk-header">
      <div><span className="eyebrow">PRICE-ONLY · SAVED DAILY CLOSES</span><h2><Activity size={18}/>Historical portfolio risk</h2>
        <p>Uses your entered current share quantities held constant across aligned market sessions.</p>
      </div>
      <button type="button" className="button secondary" disabled={loading} onClick={() => setReload(value => value + 1)}><RefreshCw size={14}/>{loading ? 'Calculating…' : 'Refresh estimate'}</button>
    </header>
    {loading && <p className="portfolio-risk-state" role="status">Aligning up to 252 saved XNYS sessions…</p>}
    {error && <p className="portfolio-risk-state" role="alert"><ShieldAlert size={15}/>{error}</p>}
    {!loading && !error && summary && !ready && <p className="portfolio-risk-state" role="status"><ShieldAlert size={15}/>{statusMessage(summary)}</p>}
    {ready && summary && <>
      <div className="portfolio-risk-metrics">
        <article><span>95% one-session VaR</span><strong>{dollars(summary.var_1d_value)}</strong><small>{pct(summary.var_1d_pct)} of the latest common value</small></article>
        <article><span>Average of worst 5%</span><strong>{dollars(summary.expected_shortfall_value)}</strong><small>{pct(summary.expected_shortfall_pct)} of the latest common value</small></article>
        <article><span>Annualized daily volatility</span><strong>{pct(summary.annualized_volatility_pct)}</strong><small>Sample deviation × √252</small></article>
        <article><span>Worst observed session</span><strong className="negative">{pct(summary.worst_day_pct)}</strong><small>{summary.worst_day_from} → {summary.worst_day_to}</small></article>
        <article><span>Maximum observed drawdown</span><strong className="negative">{pct(summary.max_drawdown_pct)}</strong><small>Across aligned portfolio close values</small></article>
      </div>
      <p className="portfolio-risk-coverage">{summary.observations} valid adjacent-session returns · {pct(summary.coverage_pct)} of the 252-session window · latest common close {summary.common_as_of} · value {dollars(summary.latest_common_value)}</p>
      {!!summary.worst_day_contributors?.length && <details className="portfolio-risk-method"><summary>What contributed to the worst observed session?</summary><p>Change in value for today's share quantities, from {summary.worst_day_from} to {summary.worst_day_to}. Percentages are points of the portfolio's starting value for that session.</p><div className="portfolio-risk-table-wrap"><table><thead><tr><th>Holding</th><th>Value change</th><th>Contribution</th></tr></thead><tbody>{summary.worst_day_contributors.map(item=><tr key={item.symbol}><th scope="row">{item.symbol}</th><td>{dollars(item.change_value)}</td><td>{item.contribution_pct>=0?'+':''}{item.contribution_pct.toFixed(2)} pp</td></tr>)}</tbody></table></div><p>Positive contributions offset losses. This uses saved price changes and current quantities; it does not establish the cause of the move.</p></details>}
      {summary.low_sample && <p className="portfolio-risk-warning">Limited sample: fewer than 60 observations makes the 95% tail estimate especially sensitive to individual days.</p>}
    </>}
    {summary ? <details className="portfolio-risk-method">
      <summary>Coverage and method</summary>
      <div className="portfolio-risk-table-wrap"><table><thead><tr><th>Holding</th><th>Saved daily bars</th><th>Latest bar</th><th>Saved source labels</th></tr></thead><tbody>
        {summary.coverage.map(item => <tr key={item.symbol}><th scope="row">{item.symbol}</th><td>{item.bar_count}</td><td>{item.latest_bar_date || 'No saved bars'}</td><td>{item.sources.length ? item.sources.join(' · ') : 'Unknown'}</td></tr>)}
      </tbody></table></div>
      <p>VaR is the nearest-rank empirical 5th percentile of observed one-session portfolio returns; the tail average is the mean of the worst 5% of sampled sessions. Returns require every holding's saved close on both adjacent XNYS sessions. Dollar figures scale those historical percentages by the latest common saved-close value.</p>
      <p>This is a backward-looking price-only estimate, not a maximum loss or forecast. It assumes today's share quantities were held throughout the sample and excludes cash, options, changes in holdings, dividends, fees, and taxes. Historical estimates can miss future extreme losses.</p>
      <p className="portfolio-risk-sources">Method references: <a href="https://www.occ.gov/news-issuances/bulletins/1999/bulletin-1999-2.html" target="_blank" rel="noreferrer">OCC risk-measure overview</a> · <a href="https://www.bis.org/committees/bcbs/basel-framework/standard/srp?allChapters=true&amp;ttdate=2028-04-20" target="_blank" rel="noreferrer">BIS notes on backward-looking VaR limitations</a>.</p>
    </details> : null}
  </section>;
}
