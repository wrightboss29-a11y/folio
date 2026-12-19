import test from 'node:test';
import assert from 'node:assert/strict';
import { ruleRestorePayload, eventRestorePayload } from '../src/undoDeleteLogic.ts';

test('a rule is restored with its id, target and a boolean enabled flag', () => {
  assert.deepEqual(ruleRestorePayload({ id: 'abc', kind: 'rsi_below', target_type: 'symbol', target: 'NVDA', enabled: 1, threshold: 30 }),
    { id: 'abc', kind: 'rsi_below', target_type: 'symbol', target: 'NVDA', enabled: true, threshold: 30 });
  assert.equal(ruleRestorePayload({ id: 'x', kind: 'filing', target_type: 'all', target: '', enabled: 0, threshold: null }).enabled, false);
});

test('only manually added dated earnings or company events can be recreated', () => {
  const event = { id: 'e1', symbol: 'MU', kind: 'earnings', title: 'MU results', summary: '', url: 'https://example.com/mu', published_at: '2026-01-01T00:00:00Z', occurs_at: '2026-03-20T20:00:00+00:00', source: 'Manually confirmed' };
  assert.deepEqual(eventRestorePayload(event), { symbol: 'MU', kind: 'earnings', title: 'MU results', url: 'https://example.com/mu', occurs_at: '2026-03-20T20:00:00+00:00', summary: '' });
  assert.equal(eventRestorePayload({ ...event, source: 'SEC' }), null);
  assert.equal(eventRestorePayload({ ...event, occurs_at: null }), null);
  assert.equal(eventRestorePayload({ ...event, kind: 'macro' }), null);
  assert.equal(eventRestorePayload(undefined), null);
});
