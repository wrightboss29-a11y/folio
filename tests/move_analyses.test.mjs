import test from 'node:test';
import assert from 'node:assert/strict';
import { recentMoveAnalyses } from '../src/moveAnalyses.ts';

test('selects only automatic move analyses, newest first, with a bounded count', () => {
  const jobs = [
    { id: 'auto-move:NVDA:2026-10-18', created_at: '2026-10-18T15:00:00Z' },
    { id: 'news:NVDA:123', created_at: '2026-10-19T15:00:00Z' },
    { id: 'auto-move:MU:2026-10-19', created_at: '2026-10-19T14:00:00Z' },
    { id: 'auto-move:AVGO:2026-10-17', created_at: '2026-10-17T14:00:00Z' },
  ];
  assert.deepEqual(recentMoveAnalyses(jobs, 2).map(job => job.id), [
    'auto-move:MU:2026-10-19',
    'auto-move:NVDA:2026-10-18',
  ]);
  assert.equal(jobs[0].id, 'auto-move:NVDA:2026-10-18');
});
