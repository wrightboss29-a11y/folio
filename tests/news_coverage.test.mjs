import test from 'node:test';
import assert from 'node:assert/strict';
import { filterCompanyCoverage } from '../src/newsCoverage.ts';

const rows = [
  { symbol:'NVDA', count:0, sourceState:'Recent', hasRecentCheck:true, hasPausedFeed:false },
  { symbol:'MSFT', count:0, sourceState:'Check pending', hasRecentCheck:false, hasPausedFeed:false },
  { symbol:'AVGO', count:3, sourceState:'Recent', hasRecentCheck:true, hasPausedFeed:true },
  { symbol:'AMD', count:2, sourceState:'Unavailable', hasRecentCheck:false, hasPausedFeed:false },
  { symbol:'INTC', count:1, sourceState:'Partial', hasRecentCheck:true, hasPausedFeed:false },
];

test('coverage filters distinguish missing stories from missing source checks', () => {
  assert.deepEqual(filterCompanyCoverage(rows, 'no-story').map(row => row.symbol), ['NVDA', 'MSFT']);
  assert.deepEqual(filterCompanyCoverage(rows, 'no-recent-check').map(row => row.symbol), ['MSFT', 'AMD']);
});

test('coverage filters identify incomplete connectors and paused feeds even when another source is recent', () => {
  assert.deepEqual(filterCompanyCoverage(rows, 'connector-check').map(row => row.symbol), ['MSFT']);
  assert.deepEqual(filterCompanyCoverage(rows, 'source-attention').map(row => row.symbol), ['AVGO', 'AMD']);
});
