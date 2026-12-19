import { useMemo, useState, type ReactNode } from 'react';
import './ux.css';
import { withPanelBoundary } from './PanelBoundary';
import { AlertTriangle, Calculator, CircleHelp, ShieldCheck } from 'lucide-react';
import type { Instrument } from './types';
import { analyzeMarginHealth, analyzeOptionStrategy, countScenarioOutperformance, optionPositionPnlAtExpiry, returnPercent, type MarginHealth } from './optionsAnalytics';
import './options.css';

type Strategy = 'long_call' | 'call_spread' | 'long_put' | 'put_spread' | 'call_credit' | 'put_credit' | 'covered_call' | 'protective_put' | 'cash_put' | 'long_straddle' | 'long_strangle';
type Scenario = { move: number; terminal: number; option: number; shares: number; leveraged: number; leveragedVolatile: number; margin: number; marginHealth: MarginHealth | null };
const choices: { id: Strategy; label: string; direction: string; premiumLabel: string }[] = [
  { id: 'long_call', label: 'Buy call', direction: 'Bullish', premiumLabel: 'Call premium per share' },
  { id: 'call_spread', label: 'Call debit spread', direction: 'Bullish · defined risk', premiumLabel: 'Net debit per share' },
  { id: 'long_put', label: 'Buy put', direction: 'Bearish', premiumLabel: 'Put premium per share' },
  { id: 'put_spread', label: 'Put debit spread', direction: 'Bearish · defined risk', premiumLabel: 'Net debit per share' },
  { id: 'call_credit', label: 'Call credit spread', direction: 'Bearish · defined risk', premiumLabel: 'Net credit per share' },
  { id: 'put_credit', label: 'Put credit spread', direction: 'Bullish · defined risk', premiumLabel: 'Net credit per share' },
  { id: 'covered_call', label: 'Covered call', direction: 'Shares + call income · upside capped', premiumLabel: 'Call credit per share' },
  { id: 'protective_put', label: 'Protective put', direction: 'Shares + downside floor', premiumLabel: 'Put premium per share' },
  { id: 'cash_put', label: 'Cash-secured put', direction: 'Bullish · cash collateral', premiumLabel: 'Put credit per share' },
  { id: 'long_straddle', label: 'Long straddle', direction: 'Volatility · either direction', premiumLabel: 'Combined call + put premium per share' },
  { id: 'long_strangle', label: 'Long strangle', direction: 'Volatility · either direction · lower cost', premiumLabel: 'Combined call + put premium per share' },
];
const dollars = (x: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 }).format(x);
const exactDollars = (x: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 2 }).format(x);
const moves = [-50, -30, -20, -10, 0, 10, 20, 30, 50];
const PATH_SWING = 0.05;
function fieldNumber(value: string, fallback = 0) { const number = Number(value); return Number.isFinite(number) ? number : fallback; }
function returnText(pnl: number, basis: number, label: string) { const value = returnPercent(pnl, basis); return value == null ? '' : `${value > 0 ? '+' : ''}${value.toFixed(1)}% of ${label}`; }
function returnSummary(pnl: number, riskBasis: number, riskLabel: string, capital: number) { return [returnText(pnl,riskBasis,riskLabel),returnText(pnl,capital,'capital')].filter(Boolean).join(' · '); }

function twoXReturn(capital: number, start: number, terminal: number, days: number, swing = 0) {
  const trend = Math.log(terminal / start) / days;
  const shocks = Array.from({ length: days }, (_, i) => i % 2 === 0 ? swing : -swing);
  const averageShock = shocks.reduce((sum, value) => sum + value, 0) / days;
  let factor = 1;
  for (const shock of shocks) {
    const underlyingDaily = Math.exp(trend + shock - averageShock) - 1;
    factor *= Math.max(0, 1 + 2 * underlyingDaily);
  }
  return capital * (factor - 1);
}

function PnlChart({ rows }: { rows: Scenario[] }) {
  const all = rows.flatMap(x => [x.option, x.shares, x.leveraged, x.leveragedVolatile, x.margin]);
  const low = Math.min(0, ...all), high = Math.max(0, ...all), span = high - low || 1;
  const x = (i: number) => 42 + i / Math.max(rows.length - 1, 1) * 700;
  const y = (v: number) => 188 - (v - low) / span * 160;
  const zero = y(0);
  const series: { key: keyof Pick<Scenario, 'option' | 'shares' | 'leveraged' | 'leveragedVolatile' | 'margin'>; label: string; color: string }[] = [
    { key: 'option', label: 'Selected options position', color: '#276149' },
    { key: 'shares', label: 'Cash shares', color: '#708392' },
    { key: 'leveraged', label: '2× daily proxy', color: '#ba8444' },
    { key: 'leveragedVolatile', label: '2× with daily swings', color: '#cc6958' },
    { key: 'margin', label: 'Leveraged shares', color: '#8c6ca4' },
  ];
  return <section className="panel options-chart-panel"><div className="options-section-head"><div><span className="eyebrow">EXPIRATION SCENARIOS</span><h2>Same market move. Different risk.</h2><p>Estimated profit or loss at expiration, under each price scenario.</p></div><span className="options-units">USD · before fees and taxes</span></div>
    <div className="options-chart-wrap"><svg viewBox="0 0 770 225" role="img" aria-label="Scenario profit and loss comparison chart">
      {[0, 1, 2, 3].map(i => { const value = high - span * i / 3; return <g key={i}><line x1="40" x2="750" y1={y(value)} y2={y(value)} stroke={Math.abs(value) < span / 100 ? '#9aa59c' : '#e8ebe5'} strokeDasharray={Math.abs(value) < span / 100 ? '4 4' : undefined}/><text x="0" y={y(value) + 4} fill="#859087" fontSize="10">{dollars(value)}</text></g>; })}
      {series.map(s => <polyline key={s.key} points={rows.map((r, i) => `${x(i)},${y(r[s.key])}`).join(' ')} fill="none" stroke={s.color} strokeWidth={s.key === 'option' ? 3.5 : 2.4} strokeLinecap="round" strokeLinejoin="round"/>)}
      {rows.map((r, i) => <text key={r.move} x={x(i)} y="213" textAnchor="middle" fill="#78847b" fontSize="10">{r.move > 0 ? '+' : ''}{r.move}%</text>)}
      <text x="752" y={Math.max(14, Math.min(202, zero - 5))} textAnchor="end" fill="#6d7b71" fontSize="9">break-even P/L</text>
    </svg></div><div className="options-legend">{series.map(s => <span key={s.key}><i style={{ background: s.color }}/>{s.label}</span>)}</div>
  </section>;
}

function Metric({ label, value, note, tone }: { label: string; value: string; note: string; tone?: string }) {
  return <div className={'options-metric ' + (tone || '')}><span>{label}</span><strong>{value}</strong><small>{note}</small></div>;
}

function OutperformanceMap({ rows, overBudget }: { rows: Scenario[]; overBudget: boolean }) {
  const counts = countScenarioOutperformance(rows);
  const score = (wins: number) => `${wins} / ${counts.tested}`;
  return <section className="panel options-outperformance"><div className="options-section-head"><div><h2>Where this option structure pulls ahead</h2><p>Price endpoints where its expiration P/L exceeds each alternative, using the same starting account capital.{overBudget && ' This position needs more than that capital, so the counts compare different dollar amounts.'}</p></div></div><div className="options-outperformance-grid"><Metric label="2× · smooth path" value={score(counts.smoothTwoX)} note="tested price endpoints"/><Metric label="2× · volatile path" value={score(counts.volatileTwoX)} note="tested price endpoints"/><Metric label="Leveraged shares" value={score(counts.margin)} note="tested price endpoints"/></div><p className="options-outperformance-note">These are counts across the nine displayed price cases, not odds or a forecast. Option premium is included; share borrowing interest is included. The margin comparison does not model broker liquidation, and the 2× paths are simplified illustrations.</p></section>;
}

function Input({ label, children, help }: { label: string; children: ReactNode; help?: string }) {
  return <label className="field-label options-field">{label}{children}{help && <small>{help}</small>}</label>;
}

function OptionsLab({ instruments }: { instruments: Instrument[] }) {
  const available = instruments.filter(i => i.status === 'watching');
  const initial = available.find(i => i.quote?.close) || available.find(i => i.symbol === 'NVDA') || available[0];
  const [symbol, setSymbol] = useState(initial?.symbol || 'NVDA');
  const instrument = available.find(i => i.symbol === symbol);
  const [manualSpot, setManualSpot] = useState('');
  const [budget, setBudget] = useState('1000');
  const [days, setDays] = useState('60');
  const [leverage, setLeverage] = useState('2');
  const [borrowApr, setBorrowApr] = useState('12');
  const [maintenancePct, setMaintenancePct] = useState('25');
  const [riskFreeApr, setRiskFreeApr] = useState('0');
  const [impliedVolatility, setImpliedVolatility] = useState('');
  const [strategy, setStrategy] = useState<Strategy>('call_spread');
  const [firstStrike, setFirstStrike] = useState('');
  const [secondStrike, setSecondStrike] = useState('');
  const [premium, setPremium] = useState('');
  const [contracts, setContracts] = useState('1');
  const currentPrice = instrument?.quote?.close ?? fieldNumber(manualSpot, 0);
  const capital = Math.max(0, fieldNumber(budget));
  const expiryDays = Math.max(1, Math.min(730, fieldNumber(days, 60)));
  const leverageMultiple = Math.max(1, Math.min(5, fieldNumber(leverage, 2)));
  const rate = Math.max(0, Math.min(100, fieldNumber(borrowApr, 12))) / 100;
  const maintenance = Math.max(0, Math.min(75, fieldNumber(maintenancePct, 25)));
  const modelRate = Math.max(0, Math.min(100, fieldNumber(riskFreeApr, 0)));
  const iv = Math.max(0, Math.min(500, fieldNumber(impliedVolatility, 0)));
  const a = Math.max(0, fieldNumber(firstStrike));
  const b = Math.max(0, fieldNumber(secondStrike));
  const debit = Math.max(0, fieldNumber(premium));
  const count = Math.max(1, Math.min(100, Math.floor(fieldNumber(contracts, 1))));
  const spread = strategy === 'call_spread' || strategy === 'put_spread' || strategy === 'call_credit' || strategy === 'put_credit';
  const twoSided = strategy === 'long_straddle' || strategy === 'long_strangle';
  const twoStrike = spread || strategy === 'long_strangle';
  const credit = strategy === 'call_credit' || strategy === 'put_credit' || strategy === 'covered_call' || strategy === 'cash_put';
  const includesShares = strategy === 'covered_call' || strategy === 'protective_put';
  const profitAbove = strategy === 'long_call' || strategy === 'call_spread' || strategy === 'put_credit' || strategy === 'covered_call' || strategy === 'protective_put' || strategy === 'cash_put';
  const directionValid = strategy === 'call_spread' || strategy === 'call_credit' || strategy === 'long_strangle' ? b > a : strategy === 'put_spread' || strategy === 'put_credit' ? a > b : true;
  const coveredCallStrikeValid = strategy !== 'covered_call' || a > currentPrice;
  const cashPutCreditValid = strategy !== 'cash_put' || debit < a;
  const width = spread ? Math.abs(a - b) : 0;
  const inputsReady = currentPrice > 0 && a > 0 && (!twoStrike || b > 0) && debit > 0 && directionValid && coveredCallStrikeValid && cashPutCreditValid && (!spread || debit < width);
  const totalDebit = debit * 100 * count;
  const stockNotional = currentPrice * 100 * count;
  const maxLossPerShare = strategy === 'covered_call' ? Math.max(currentPrice - debit, 0) : strategy === 'protective_put' ? Math.max(currentPrice + debit - a, 0) : strategy === 'cash_put' ? Math.max(a - debit, 0) : credit ? Math.max(width - debit, 0) : debit;
  const maxLoss = maxLossPerShare * 100 * count;
  const maxGainPerShare = strategy === 'long_call' || strategy === 'protective_put' || twoSided ? Infinity : strategy === 'long_put' ? Math.max(a - debit, 0) : strategy === 'covered_call' ? Math.max(a - currentPrice + debit, 0) : credit ? debit : Math.max(width - debit, 0);
  const maxGain = Number.isFinite(maxGainPerShare) ? maxGainPerShare * 100 * count : Infinity;
  const breakeven = strategy === 'covered_call' ? currentPrice - debit : strategy === 'protective_put' ? currentPrice + debit : strategy === 'cash_put' ? a - debit : strategy === 'long_call' || strategy === 'call_spread' || strategy === 'call_credit' ? a + debit : strategy === 'long_straddle' ? a - debit : strategy === 'long_strangle' ? a - debit : a - debit;
  const upperBreakeven = strategy === 'long_straddle' ? a + debit : strategy === 'long_strangle' ? b + debit : undefined;
  const optionAnalyticsBase = inputsReady && iv > 0 ? analyzeOptionStrategy({ strategy, spot: currentPrice, first: a, second: b, days: expiryDays, impliedVolatilityPct: iv, riskFreeRatePct: modelRate, premium: debit, contracts: count, breakeven, upperBreakeven }) : null;
  const optionAnalytics = optionAnalyticsBase && includesShares ? { ...optionAnalyticsBase, deltaShares: optionAnalyticsBase.deltaShares + 100 * count } : optionAnalyticsBase;
  const cashShares = currentPrice > 0 ? Math.floor(capital / currentPrice) : 0;
  const marginShares = currentPrice > 0 ? Math.floor(capital * leverageMultiple / currentPrice) : 0;
  const loan = Math.max(0, marginShares * currentPrice - capital);
  const scenarios = useMemo(() => {
    if (!inputsReady) return [];
    return moves.map(move => {
      const terminal = Math.max(0, currentPrice * (1 + move / 100));
      const option = optionPositionPnlAtExpiry(strategy, terminal, currentPrice, a, b, debit) * 100 * count;
      const shares = cashShares * (terminal - currentPrice);
      const leveraged = twoXReturn(capital, currentPrice, terminal, expiryDays);
      const leveragedVolatile = twoXReturn(capital, currentPrice, terminal, expiryDays, PATH_SWING);
      const margin = marginShares * (terminal - currentPrice) - loan * rate * expiryDays / 365;
      const marginHealth = analyzeMarginHealth({ price: terminal, shares: marginShares, loan, borrowingRatePct: rate * 100, days: expiryDays, maintenancePct: maintenance });
      return { move, terminal, option, shares, leveraged, leveragedVolatile, margin, marginHealth };
    });
  }, [inputsReady, currentPrice, strategy, a, b, debit, count, cashShares, capital, expiryDays, marginShares, loan, rate, maintenance]);
  const summary = scenarios.find(x => x.move === 0);
  const marginAtReference = currentPrice > 0 ? analyzeMarginHealth({ price: currentPrice, shares: marginShares, loan, borrowingRatePct: rate * 100, days: expiryDays, maintenancePct: maintenance }) : null;
  const buyingPowerRequired = strategy === 'covered_call' ? stockNotional : strategy === 'protective_put' ? stockNotional + totalDebit : strategy === 'cash_put' ? a * 100 * count : credit ? maxLoss : totalDebit;
  const riskAtMax = strategy === 'covered_call' || strategy === 'protective_put' || strategy === 'cash_put' || strategy === 'call_credit' || strategy === 'put_credit';
  const riskBasis = riskAtMax ? maxLoss : totalDebit;
  const riskBasisLabel = riskAtMax ? 'max risk' : 'debit';
  const invalidMessage = !currentPrice ? 'Connect daily prices or enter a reference share price to begin.' : !a ? 'Enter the option strike.' : twoStrike && !b ? 'Enter the second option strike.' : !debit ? `Enter the ${credit ? 'credit' : 'premium or debit'} per share.` : !directionValid ? strategy === 'long_strangle' ? 'For a strangle, the call strike must be above the put strike.' : 'For call spreads, the higher strike must be second. For put spreads, the higher strike must be first.' : !coveredCallStrikeValid ? 'For this covered-call comparison, use a call strike above the reference share price.' : !cashPutCreditValid ? 'Cash-secured put credit must be less than the strike.' : spread && debit >= width ? 'Spread credit/debit must be less than the distance between the strikes.' : '';
  const optionsOverBudget = inputsReady && buyingPowerRequired > capital;

  return <div className="options-lab">
    <section className="panel options-intro"><div><span className="eyebrow">OPTIONS · SCENARIO WORKBENCH</span><h2>Compare payoff before taking risk.</h2><p>Compare long options, debit/credit spreads, covered calls, protective puts and cash-secured puts beside cash shares, a 2× daily-reset proxy, and leveraged shares. Use current contract marks from your broker; Folio does not fetch or verify them.</p></div><div className="options-warning"><ShieldCheck size={18}/><span>Scenario math only. Folio does not select contracts, predict returns, or place orders.</span></div></section>
    <div className="options-grid">
      <section className="panel options-input-panel"><div className="options-section-head"><div><h2>Set up a comparison</h2><p>Start with a company and an expiration scenario.</p></div><Calculator size={19}/></div>
        <div className="options-input-grid">
          <Input label="Company"><select value={symbol} onChange={e => { setSymbol(e.target.value); setManualSpot(''); setFirstStrike(''); setSecondStrike(''); }} aria-label="Options company">{available.map(i => <option key={i.symbol} value={i.symbol}>{i.symbol} · {i.name}</option>)}</select></Input>
          <Input label="Reference share price" help={instrument?.quote ? (instrument.quote.date.length > 10 ? `Latest saved price · ${new Date(instrument.quote.date).toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}` : `Daily close · ${instrument.quote.date}`) : 'No connected quote; enter a current reference price.'}><input type="number" min="0.01" step="0.01" value={instrument?.quote ? instrument.quote.close : manualSpot} onChange={e => setManualSpot(e.target.value)} placeholder="Enter price" disabled={!!instrument?.quote}/></Input>
          <Input label="Comparison capital" help="Used for cash shares, the 2× proxy, and margin equity."><span className="money-input"><i>$</i><input type="number" min="1" step="100" value={budget} onChange={e => setBudget(e.target.value)}/></span></Input>
          <Input label="Days to expiration" help="The 2× proxy assumes the same smooth daily return each session."><input type="number" min="1" max="730" value={days} onChange={e => setDays(e.target.value)}/></Input>
        </div>
        <div className="options-structure"><Input label="Option structure" help={`${choices.find(c=>c.id===strategy)?.direction}. Share-backed and cash-secured structures can require much more buying power.`}><select aria-label="Option structure" value={strategy} onChange={event=>setStrategy(event.target.value as Strategy)}>{choices.map(choice=><option key={choice.id} value={choice.id}>{choice.label} · {choice.direction}</option>)}</select></Input></div>
        <div className="options-input-grid options-contract-grid">
          <Input label={strategy === 'put_spread' || strategy === 'long_strangle' ? 'Bought put strike' : strategy === 'put_credit' || strategy === 'cash_put' ? 'Sold put strike' : strategy === 'call_credit' || strategy === 'covered_call' ? 'Sold call strike' : strategy === 'protective_put' ? 'Bought protective put strike' : 'Bought option strike'} help={strategy === 'covered_call' ? 'Requires 100 shares per contract; this comparison counts their full reference-price value.' : strategy === 'protective_put' ? 'Includes 100 shares per contract plus the put premium.' : strategy === 'cash_put' ? 'Cash collateral is strike × 100 shares per contract.' : twoSided ? 'For a straddle, both options use this strike. For a strangle, this is the lower put strike.' : undefined}><input type="number" min="0.01" step="0.5" value={firstStrike} onChange={e => setFirstStrike(e.target.value)} placeholder={currentPrice ? currentPrice.toFixed(2) : 'Strike'}/></Input>
          {twoStrike && <Input label={strategy === 'long_strangle' ? 'Bought higher call strike' : strategy === 'call_spread' ? 'Sold call strike' : strategy === 'put_spread' ? 'Sold put strike' : strategy === 'call_credit' ? 'Bought higher call strike' : 'Bought lower put strike'}><input type="number" min="0.01" step="0.5" value={secondStrike} onChange={e => setSecondStrike(e.target.value)} placeholder="Other strike"/></Input>}
          <Input label={choices.find(c => c.id === strategy)!.premiumLabel} help={`${twoSided ? 'Add the call and put premiums together' : 'Enter a current contract mark'} in dollars per share. Folio does not fetch or verify options quotes.`}><span className="money-input"><i>$</i><input type="number" min="0.01" step="0.01" value={premium} onChange={e => setPremium(e.target.value)} placeholder="Required"/></span></Input>
          <Input label="Contracts"><input type="number" min="1" max="100" step="1" value={contracts} onChange={e => setContracts(e.target.value)}/></Input>
        </div>
        <details className="options-analytics-inputs"><summary>Optional volatility analysis</summary><div className="options-input-grid"><Input label="Implied volatility (%)" help="Enter the current value from your broker; Folio has no live options chain."><input type="number" min="0.1" max="500" step="0.1" value={impliedVolatility} onChange={e => setImpliedVolatility(e.target.value)} placeholder="Optional"/></Input><Input label="Risk-free rate (%)" help="A 0% default is used until you enter a current rate."><input type="number" min="0" max="100" step="0.1" value={riskFreeApr} onChange={e => setRiskFreeApr(e.target.value)}/></Input></div></details>
        {invalidMessage && <p className="options-inline-note"><CircleHelp size={14}/>{invalidMessage}</p>}
        {!invalidMessage && optionsOverBudget && <p className="options-inline-warning"><AlertTriangle size={14}/>This position requires about {exactDollars(buyingPowerRequired)} of buying power, above the {exactDollars(capital)} comparison capital. The payoff table still shows the selected contract count.</p>}
      </section>
      <aside className="panel options-compare-panel"><div className="options-section-head"><div><h2>Risk controls</h2><p>Make borrowing assumptions visible.</p></div><AlertTriangle size={18}/></div>
        <details className="options-margin-settings"><summary>Margin assumptions · {leverageMultiple}× · {Math.round(rate*10000)/100}% annual · {maintenance}% maintenance</summary><div className="options-compare-fields"><Input label="Share leverage for margin comparison" help="1× = cash shares; 2× borrows one dollar per dollar of equity."><input type="number" min="1" max="5" step="0.25" value={leverage} onChange={e => setLeverage(e.target.value)}/></Input><Input label="Borrowing rate · annual (%)" help="Edit this to match your account’s current rate."><input type="number" min="0" max="100" step="0.25" value={borrowApr} onChange={e => setBorrowApr(e.target.value)}/></Input><Input label="Maintenance requirement (%)" help="Simplified equity / position value threshold. Check your broker’s actual rules."><input type="number" min="0" max="75" step="1" value={maintenancePct} onChange={e => setMaintenancePct(e.target.value)}/></Input></div></details>
        {inputsReady && <div className="options-risk-metrics"><Metric label={credit ? 'Credit collected' : 'Option debit'} value={exactDollars(totalDebit)} note={`${count} contract${count === 1 ? '' : 's'} · ${exactDollars(debit)} per share`} tone={credit ? '' : 'risk'}/><Metric label="Maximum position loss" value={exactDollars(maxLoss)} note={includesShares ? 'Includes stock leg · before fees' : credit ? 'Maximum loss after credit · before fees' : 'Paid premium/debit · before fees'} tone="risk"/><Metric label="Break-even at expiry" value={twoSided ? `${exactDollars(breakeven)} / ${exactDollars(upperBreakeven ?? breakeven)}` : exactDollars(breakeven)} note={twoSided ? 'Profitable below the lower or above the upper price' : profitAbove ? 'Profitable above this price at expiration' : 'Profitable below this price at expiration'}/><Metric label="Maximum position gain" value={Number.isFinite(maxGain) ? exactDollars(maxGain) : 'Unlimited'} note={twoSided ? 'Unlimited on a sufficiently large move either way' : strategy === 'covered_call' ? 'Upside capped at the call strike' : strategy === 'protective_put' ? 'Long shares retain upside above the put strike' : credit ? 'Limited to the credit collected' : spread ? 'Capped by the spread width' : strategy === 'long_call' ? 'Long call payoff has no upper cap' : 'At a zero share price'}/><Metric label="Estimated buying power" value={exactDollars(buyingPowerRequired)} note={strategy === 'covered_call' || strategy === 'protective_put' ? '100 shares per contract at reference price' : strategy === 'cash_put' ? 'Cash secured at the put strike' : credit ? 'Maximum spread risk' : 'Option debit'} tone={optionsOverBudget ? 'risk' : ''}/><Metric label="Estimated margin breach price" value={loan > 0 && marginAtReference?.breachAtPrice != null ? exactDollars(marginAtReference.breachAtPrice) : 'No borrowing'} note={`${maintenance.toFixed(0)}% maintenance · includes modeled interest through expiry`} tone="risk"/></div>}
        {marginAtReference?.belowMaintenance && <p className="options-inline-warning"><AlertTriangle size={14}/>This leverage setup is already below the selected maintenance threshold at the reference price after modeled interest. Broker requirements can differ.</p>}
        {optionAnalytics && <section className="options-analytics-results"><div className="options-section-head"><div><h2>Volatility and Greeks</h2><p>Black–Scholes estimates for the selected position · {count} contract{count === 1 ? '' : 's'}</p></div></div><div className="options-analytics-grid"><Metric label="Delta" value={`${optionAnalytics.deltaShares >= 0 ? '+' : ''}${optionAnalytics.deltaShares.toFixed(1)} shares`} note="Estimated position change per $1 share move"/><Metric label="Gamma" value={`${optionAnalytics.gammaSharesPerDollar >= 0 ? '+' : '−'}${Math.abs(optionAnalytics.gammaSharesPerDollar).toFixed(2)} shares/$`} note="Estimated delta change per $1 share move"/><Metric label="Theta" value={`${optionAnalytics.thetaDollarsPerDay >= 0 ? '+' : '−'}${exactDollars(Math.abs(optionAnalytics.thetaDollarsPerDay))}/day`} note="Estimated time decay per calendar day"/><Metric label="Vega" value={`${optionAnalytics.vegaDollarsPerPoint >= 0 ? '+' : '−'}${exactDollars(Math.abs(optionAnalytics.vegaDollarsPerPoint))}/point`} note="Estimated position change per 1 IV point"/><Metric label="Model net premium" value={`${exactDollars(optionAnalytics.modelNetPremium)}/share`} note={`Entered ${exactDollars(debit)} · model uses flat ${iv.toFixed(1)}% IV`}/><Metric label="1 standard-deviation move" value={`±${exactDollars(optionAnalytics.expectedMoveDollars)}`} note={`Approximate range around ${exactDollars(currentPrice)} at expiration`}/><Metric label="Model-implied break-even probability" value={`${(optionAnalytics.probabilityProfit * 100).toFixed(1)}%`} note="Risk-neutral estimate · not real-world odds"/></div><p className="options-analytics-note">Assumes European exercise, no dividends, constant volatility and a lognormal price path. Real equity options may be American-style; volatility skew, early exercise, fees and changing volatility are omitted. Estimates are not forecasts or trade signals. <a href="https://www.optionseducation.org/advancedconcepts/black-scholes-formula" target="_blank" rel="noreferrer">Model background from the Options Industry Council ↗</a></p></section>}
        <div className="options-method-note"><strong>What the 2× line means</strong><p>It compounds a hypothetical 2× daily return along a smooth path to the chosen expiration price. Real leveraged funds reset daily; volatile paths, fees, financing, and tracking error can produce different results.</p><p>The margin line is a hold-to-expiry comparison. Folio now flags terminal prices below your simplified maintenance threshold, but does not model a broker’s intraday liquidation, changing requirements, house rules or margin interest schedule. A price dip can trigger liquidation before expiration even if it later recovers.</p><p>Enter implied volatility above to estimate Greeks and a model-implied break-even probability. These calculations use the model assumptions shown with the results; they are not contract quotes or predictions.</p></div>
      </aside>
    </div>
    {inputsReady && scenarios.length > 0 && <>
      <PnlChart rows={scenarios}/>
      <OutperformanceMap rows={scenarios} overBudget={optionsOverBudget}/>
      <section className="panel options-table-panel"><div className="options-section-head"><div><h2>Payoff by terminal price</h2><p>{symbol} reference price {exactDollars(currentPrice)} · selected structure: {choices.find(c => c.id === strategy)?.label} · {expiryDays} days</p></div><span className="options-units">{summary && `At unchanged price: ${exactDollars(summary.option)} option P/L`}</span></div>
        <div className="options-table-wrap ux-scroll" role="region" aria-label="Scenario table, scrollable" tabIndex={0}><table><caption className="ux-sr-only">Hypothetical results for each underlying price move at expiry. These are scenarios, not forecasts.</caption><thead><tr><th scope="col">Underlying move</th><th scope="col">Price at expiry</th><th scope="col">Strategy P/L</th><th scope="col">Cash shares</th><th scope="col">2× smooth path</th><th scope="col">2× volatile path</th><th scope="col">Leveraged shares</th><th scope="col">Margin equity / status</th></tr></thead><tbody>{scenarios.map(row => <tr key={row.move}><th scope="row">{row.move > 0 ? '+' : ''}{row.move}%</th><td>{exactDollars(row.terminal)}</td><td className={row.option >= 0 ? 'positive' : 'negative'}>{exactDollars(row.option)}<small>{returnSummary(row.option,riskBasis,riskBasisLabel,capital)}</small></td><td className={row.shares >= 0 ? 'positive' : 'negative'}>{exactDollars(row.shares)}<small>{returnText(row.shares,capital,'capital')}</small></td><td className={row.leveraged >= 0 ? 'positive' : 'negative'}>{exactDollars(row.leveraged)}<small>{returnText(row.leveraged,capital,'capital')}</small></td><td className={row.leveragedVolatile >= 0 ? 'positive' : 'negative'}>{exactDollars(row.leveragedVolatile)}<small>{returnText(row.leveragedVolatile,capital,'capital')} · same expiry price</small></td><td className={row.margin >= 0 ? 'positive' : 'negative'}>{exactDollars(row.margin)}<small>{returnText(row.margin,capital,'capital')} · interest included</small></td><td className={row.marginHealth?.belowMaintenance ? 'negative' : 'positive'}>{row.marginHealth?.equityRatio == null ? '—' : `${(row.marginHealth.equityRatio * 100).toFixed(1)}%`}<small>{row.marginHealth?.belowMaintenance ? 'Below maintenance at expiry' : 'Above maintenance at expiry'}</small></td></tr>)}</tbody></table></div>
        <div className="options-method-note options-source-note"><strong>Market data status</strong><p>Folio does not have an options-chain provider connected. Premiums and strikes are entered by you and are not refreshed or verified; the expiration table is payoff math, not a quote or order ticket. Long options and debit spreads can lose their full premium/debit. Credit spreads have capped but substantially larger losses than their credit received.</p><p>The volatile 2× path adds alternating 5% daily log-return swings while preserving the same ending share price. This isolates path dependence in a simplified illustration; it is not a historical fund backtest, forecast, or comparison of live products.</p></div>
      </section>
    </>}
  </div>;
}
export default withPanelBoundary(OptionsLab, 'Options lab');
