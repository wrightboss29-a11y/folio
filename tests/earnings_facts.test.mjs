import test from 'node:test';
import assert from 'node:assert/strict';
import { reportedQuarterFacts, reportedQuarterComparisons } from '../src/earningsFacts.ts';

const sec = (metric, period, value, unit = 'USD') => ({
  id: `sec-fact:NVDA:${metric}:${period}`,
  source: 'SEC CompanyFacts (10-Q)',
  url: 'https://www.sec.gov/Archives/edgar/data/1045810/filing.txt',
  text: `SEC standardized reported fact for NVDA: ${metric} = ${value} ${unit} for reporting period ending ${period}; form 10-Q.`,
});

test('quarter context preserves dated values, units, and SEC filing links', () => {
  const facts = reportedQuarterFacts([
    sec('revenue', '2026-06-30', '52.3e9'),
    sec('revenue', '2026-03-31', '44.1e9'),
    sec('diluted_eps', '2026-06-30', '1.08', 'USD/shares'),
  ]);
  assert.deepEqual(facts.map(({ metric, period, value, unit }) => ({ metric, period, value, unit })), [
    { metric: 'Diluted EPS', period: '2026-06-30', value: '1.08', unit: 'USD/shares' },
    { metric: 'Revenue', period: '2026-06-30', value: '52.3e9', unit: 'USD' },
    { metric: 'Revenue', period: '2026-03-31', value: '44.1e9', unit: 'USD' },
  ]);
  assert.ok(facts.every(fact => fact.url.startsWith('https://www.sec.gov/Archives/')));
});

test('quarter context ignores publisher values, unsupported metrics, and non-SEC links', () => {
  const facts = reportedQuarterFacts([
    { ...sec('revenue', '2026-06-30', '52'), source: 'Publisher news' },
    { ...sec('revenue', '2026-06-30', '52'), url: 'https://example.com/filing.txt' },
    sec('stock_price', '2026-06-30', '52'),
  ]);
  assert.deepEqual(facts, []);
});

test('quarter comparisons show both sequential and year-over-year figures with filing links', () => {
  const results=reportedQuarterComparisons([sec('revenue','2026-06-30','120'),sec('revenue','2026-03-31','100'),sec('revenue','2025-06-30','80')]);
  assert.deepEqual(results.map(item=>item.basis),['sequential','year over year']);
  assert.ok(Math.abs(results[0].percentChange-20)<1e-9);
  assert.ok(Math.abs(results[1].percentChange-50)<1e-9);
  assert.ok(results.every(item=>item.symbol==='NVDA'&&item.currentUrl.includes('/Archives/')&&item.priorUrl.includes('/Archives/')));
});

test('negative latest values never cause an older positive period to masquerade as current', () => {
  assert.deepEqual(reportedQuarterComparisons([sec('net_income','2026-06-30','-5'),sec('net_income','2026-03-31','100'),sec('net_income','2025-12-31','80')]),[]);
  const zero=reportedQuarterComparisons([sec('revenue','2026-06-30','0'),sec('revenue','2026-03-31','100')]);
  assert.equal(zero[0].percentChange,-100);
});

test('comparisons never mix companies, units, or zero and negative prior values', () => {
  const other={...sec('revenue','2026-03-31','100'),id:'sec-fact:AMD:revenue:2026-03-31'};
  assert.deepEqual(reportedQuarterComparisons([sec('revenue','2026-06-30','120'),other]),[]);
  assert.deepEqual(reportedQuarterComparisons([sec('revenue','2026-06-30','120'),sec('revenue','2026-03-31','100','EUR')]),[]);
  assert.deepEqual(reportedQuarterComparisons([sec('net_income','2026-06-30','10'),sec('net_income','2026-03-31','-2')]),[]);
});

test('reported facts require valid dates and original HTTPS SEC filing paths', () => {
  const valid=sec('revenue','2026-06-30','100');
  assert.deepEqual(reportedQuarterFacts([{...valid,url:'http://www.sec.gov/Archives/edgar/data/1/2'},{...valid,url:'https://www.sec.gov/other/page'},{...valid,url:'https://user@www.sec.gov/Archives/edgar/data/1/2'},sec('revenue','2026-02-30','100')]),[]);
});

test('a missing current-quarter metric cannot be shown as the current card comparison',()=>{
 const evidence=[sec('revenue','2026-03-31','120'),sec('revenue','2025-12-31','100')];
 assert.equal(reportedQuarterComparisons(evidence,'2026-06-30').length,0);
 assert.equal(reportedQuarterComparisons(evidence,'2026-03-31').length,1);
});
