import { ExternalLink } from 'lucide-react';
import { withPanelBoundary } from './PanelBoundary';

const terms = ['3-month', '6-month', '1-year', '2-year', '5-year', '10-year', '30-year'];
type TreasuryEvidence = {id:string; text:string; url:string};

function TreasuryCurve({ evidence }: { evidence: TreasuryEvidence[] }) {
  const latest = evidence.filter(item => /^treasury:yield-curve:\d{4}-\d{2}-\d{2}$/.test(item.id))
    .sort((a, b) => b.id.localeCompare(a.id))[0];
  const block = latest?.text.match(/Reported indicative yields: (.+?)\. These are Treasury par yields/)?.[1] ?? '';
  const values = new Map([...block.matchAll(/(\d+-(?:month|year)) (-?\d+\.\d+)%/g)].map(([, term, rate]) => [term, Number(rate)]));
  const rates = terms.flatMap(term => values.has(term) ? [{term, rate:values.get(term)!}] : []);
  if (!latest || !rates.length) return null;
  const dataDate = latest.id.split(':').at(-1)!;
  const ten = values.get('10-year');
  const two = values.get('2-year');
  const spread = ten == null || two == null ? null : Math.round((ten - two) * 100);
  const minimum = Math.min(...rates.map(item => item.rate));
  const amplitude = Math.max(...rates.map(item => item.rate)) - minimum || 1;
  const x = (term: string) => 24 + terms.indexOf(term) * 65;
  const y = (rate: number) => 88 - (rate - minimum) / amplitude * 64;
  let source: string | undefined;
  try {
    const parsed = new URL(latest.url);
    if (parsed.protocol === 'https:' && parsed.hostname === 'home.treasury.gov') source = parsed.href;
  } catch { /* An unavailable source link does not affect saved rates. */ }
  return <section className="panel treasury-curve" aria-label="U.S. Treasury par yield curve">
    <header><div><h2>U.S. Treasury yield curve</h2><p>Reported par yields · <time dateTime={dataDate}>{dataDate}</time></p></div>
      {source&&<a href={source} className="text-button" target="_blank" rel="noreferrer">Treasury data <ExternalLink size={13}/></a>}</header>
    {rates.length>1&&<svg className="treasury-curve-chart" viewBox="0 0 440 108" aria-hidden="true">
      <polyline points={rates.map(({term,rate})=>`${x(term)},${y(rate)}`).join(' ')} fill="none" stroke="currentColor" strokeWidth="2"/>
      {rates.map(({term,rate})=><circle key={term} cx={x(term)} cy={y(rate)} r="4" fill="currentColor"/>)}
    </svg>}
    <dl>{rates.map(({term,rate})=><div key={term}><dt>{term}</dt><dd>{rate.toFixed(2)}%</dd></div>)}
      {spread!=null&&<div><dt>10-year minus 2-year</dt><dd>{spread>0?'+':''}{spread} bp</dd></div>}</dl>
  </section>;
}
export default withPanelBoundary(TreasuryCurve, 'Treasury curve');
