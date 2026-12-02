import test from 'node:test';
import assert from 'node:assert/strict';
import { displayNewsExcerpt, hasEarningsFactRestatement, hasSubstantiveNewsExcerpt, isLimitedEarningsPeriodAnalysis, isLimitedPublisherAnalysis, newsAnalysisForStory } from '../src/newsQuality.ts';

test('news excerpts retain the opening paragraph unless it repeats the headline', () => {
  assert.equal(displayNewsExcerpt('Headline', 'First paragraph.\nSecond paragraph.'), 'First paragraph.\nSecond paragraph.');
  assert.equal(displayNewsExcerpt('Headline', 'Headline\nFirst paragraph.\nSecond paragraph.'), 'First paragraph.\nSecond paragraph.');
  assert.equal(displayNewsExcerpt('Headline', 'Single paragraph.'), 'Single paragraph.');
});

test('headline repetition and publisher labels are not enough for automatic analysis', () => {
  const title = 'NVIDIA announces new accelerator platform';
  assert.equal(hasSubstantiveNewsExcerpt(title, `${title} · Publisher`), false);
  assert.equal(hasSubstantiveNewsExcerpt(title, ''), false);
});

test('saved publisher analysis from a headline-only source is marked limited', () => {
  const title = 'Groups fight Meta secrecy over data center records';
  assert.equal(isLimitedPublisherAnalysis([{ title, text: `${title}\n${title} · American Press`, source: 'Publisher news · AI and infrastructure' }]), true);
  assert.equal(isLimitedPublisherAnalysis([{ title, text: `${title}\nCompany executives described a detailed investment plan with specific timing and customer capacity commitments.`, source: 'Publisher news' }]), false);
  assert.equal(isLimitedPublisherAnalysis([{ title, text: `${title}\n${title}`, source: 'NVIDIA Investor Relations' }]), false);
});

test('a useful source excerpt with details beyond the headline is eligible', () => {
  assert.equal(hasSubstantiveNewsExcerpt(
    'NVIDIA announces new accelerator platform',
    'Company executives said production capacity will increase as several customers expand deployments and supplier commitments improve delivery timing.'
  ), true);
});

test('multiple SEC metrics from one quarter are still limited earnings evidence', () => {
  const evidence = ['revenue', 'net_income', 'diluted_eps'].map(metric => ({
    id: `sec-fact:META:${metric}:2026-06-30`, source: 'SEC CompanyFacts (10-Q)',
  }));
  assert.equal(isLimitedEarningsPeriodAnalysis(evidence), true);
});

test('same SEC metric across dated quarters supports an earnings comparison', () => {
  const evidence = ['2025-06-30', '2026-06-30'].map(period => ({
    id: `sec-fact:META:revenue:${period}`, source: 'SEC CompanyFacts (10-Q)',
  }));
  assert.equal(isLimitedEarningsPeriodAnalysis(evidence), false);
});

test('earnings reasoning that only repeats the linked figure is marked as a fact restatement', () => {
  assert.equal(hasEarningsFactRestatement({
    facts:[{quote:'Reported revenue = 100 USD for period ending 2026-06-30',source_id:'sec-fact:X:revenue:2026-06-30'}],
    reasoning:[{text:'The most recent comparable reported period for revenue is 100 USD for 2026-06-30.',source_ids:['sec-fact:X:revenue:2026-06-30']}],
  }),true);
  assert.equal(hasEarningsFactRestatement({
    facts:[{quote:'Reported revenue = 100 USD for period ending 2026-06-30',source_id:'sec-fact:X:revenue:2026-06-30'}],
    reasoning:[{text:'Revenue increased from 90 to 100 USD between the reported periods.',source_ids:['sec-fact:X:revenue:2026-06-30','sec-fact:X:revenue:2026-03-31']}],
  }),false);
});

test('only a single-source analysis is attached to an individual story', () => {
  const story = { id: 'story-1' };
  const single = { id: 'single', result: { evidence: [story] } };
  const marketBrief = { id: 'brief', result: { evidence: [story, { id: 'story-2' }] } };
  assert.equal(newsAnalysisForStory([marketBrief, single], 'story-1'), single);
  assert.equal(newsAnalysisForStory([marketBrief], 'story-1'), undefined);
});

test('queued story reviews attach immediately while unrelated reports stay separate', () => {
 const queued={id:'queued',story_evidence_id:'story-1',result:null};
 const report={id:'report',story_evidence_id:null,result:{evidence:[{id:'story-1'}]}};
 assert.equal(newsAnalysisForStory([report,queued],'story-1'),queued);
 assert.equal(newsAnalysisForStory([report],'story-1'),undefined);
});
test('a ready review is preferred over a failed duplicate of the same story',()=>{
 const failed={id:'failed',status:'error',story_key:'same',result:null};
 const ready={id:'ready',status:'ready',story_key:'same',result:{evidence:[{id:'other-feed-id'}]}};
 assert.equal(newsAnalysisForStory([failed,ready],'story-1','same'),ready);
});
