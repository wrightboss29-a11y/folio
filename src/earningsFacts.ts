type Evidence = { id: string; text: string; url: string; source: string };

export type ReportedQuarterFact = {
  symbol: string;
  metric: string;
  period: string;
  value: string;
  unit: string;
  url: string;
};

export type ReportedQuarterComparison = {
  symbol: string;
  metric: string;
  currentPeriod: string;
  priorPeriod: string;
  basis: 'sequential' | 'year over year';
  percentChange: number;
  currentUrl: string;
  priorUrl: string;
};

const metricLabels: Record<string, string> = {
  revenue: 'Revenue',
  operating_income: 'Operating income',
  net_income: 'Net income',
  diluted_eps: 'Diluted EPS',
  operating_cash_flow: 'Operating cash flow',
  capital_expenditures: 'Capital expenditures',
};

/** Extract only dated, SEC Archives-linked quarterly figures from saved evidence. */
export function reportedQuarterFacts(evidence: Evidence[]): ReportedQuarterFact[] {
  const facts: ReportedQuarterFact[] = [];
  const seen = new Set<string>();
  for (const item of evidence) {
    const match = item.id.match(/^sec-fact:([A-Z0-9.-]+):([a-z_]+):(\d{4}-\d{2}-\d{2})$/);
    if (!match || !/SEC CompanyFacts/i.test(item.source || '')) continue;
    const date = new Date(`${match[3]}T00:00:00Z`);
    if (!Number.isFinite(date.valueOf()) || date.toISOString().slice(0,10)!==match[3]) continue;
    let link: URL;
    try { link = new URL(item.url); } catch { continue; }
    if (link.protocol !== 'https:' || link.username || link.password || !['www.sec.gov','sec.gov'].includes(link.hostname.toLowerCase()) || !link.pathname.startsWith('/Archives/edgar/data/')) continue;
    const metric = metricLabels[match[2]];
    if (!metric) continue;
    const valueMatch = item.text.match(/=\s*(-?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?)\s+(.+?)(?:\s+for reporting period ending|\s*;\s*quarterly reporting period)/i);
    if (!valueMatch) continue;
    const key = `${match[1]}|${match[2]}|${match[3]}|${valueMatch[2].trim()}`;
    if (seen.has(key)) continue;
    seen.add(key);
    facts.push({ symbol: match[1], metric, period: match[3], value: valueMatch[1], unit: valueMatch[2].trim(), url: item.url });
  }
  return facts.sort((a, b) => a.metric.localeCompare(b.metric) || b.period.localeCompare(a.period));
}

/** Compare the latest reported value with clearly dated, same-issuer and same-unit periods. */
export function reportedQuarterComparisons(evidence: Evidence[], requiredCurrentPeriod?: string): ReportedQuarterComparison[] {
  const priority = ['Revenue', 'Diluted EPS', 'Operating income', 'Net income', 'Operating cash flow', 'Capital expenditures'];
  const facts = reportedQuarterFacts(evidence);
  const symbols = [...new Set(facts.map(fact => fact.symbol))];
  return symbols.flatMap(symbol => priority.flatMap(metric => {
    const series = facts.filter(fact => fact.symbol === symbol && fact.metric === metric && Number.isFinite(Number(fact.value)));
    if (series.length < 2) return [];
    const current = series[0];
    if (requiredCurrentPeriod && current.period !== requiredCurrentPeriod) return [];
    const currentTime = Date.parse(`${current.period}T00:00:00Z`);
    const prior = series.slice(1).map(fact => ({
      fact,
      days: (currentTime - Date.parse(`${fact.period}T00:00:00Z`)) / 86400000,
    })).filter(item => item.fact.unit === current.unit && item.days > 0);
    const currentValue = Number(current.value);
    if (currentValue < 0 || !Number.isFinite(currentTime)) return [];
    return ([{basis:'sequential' as const,min:70,max:120,target:90},{basis:'year over year' as const,min:330,max:400,target:365}]).flatMap(window => {
      const comparison=prior.filter(item=>item.days>=window.min&&item.days<=window.max).sort((a,b)=>Math.abs(a.days-window.target)-Math.abs(b.days-window.target))[0];
      if (!comparison) return [];
      const previousValue=Number(comparison.fact.value);
      if (!(previousValue>0)) return [];
      const percentChange=((currentValue/previousValue)-1)*100;
      if (!Number.isFinite(percentChange)) return [];
      return [{symbol,metric,currentPeriod:current.period,priorPeriod:comparison.fact.period,basis:window.basis,percentChange,currentUrl:current.url,priorUrl:comparison.fact.url}];
    });
  }));
}
