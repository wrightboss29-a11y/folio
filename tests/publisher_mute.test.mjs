import test from 'node:test';
import assert from 'node:assert/strict';
import { cleanMuted, readMuted, toggleMuted, applyMute, MUTED_KEY, MAX_MUTED } from '../src/publisherMute.ts';

const store = value => ({ getItem: key => (key === MUTED_KEY ? value : null) });

test('saved names are cleaned, de-duplicated ignoring case and limited', () => {
  assert.deepEqual(readMuted(store('["Reuters"," reuters ","",5,"AP"]')), ['Reuters', 'AP']);
  assert.deepEqual(readMuted(store('oops')), []);
  assert.deepEqual(readMuted(null), []);
  assert.equal(cleanMuted(Array.from({ length: 80 }, (_, i) => `Pub ${i}`)).length, MAX_MUTED);
  assert.deepEqual(cleanMuted(['x'.repeat(81)]), []);
});

test('toggle mutes and un-mutes ignoring case', () => {
  assert.deepEqual(toggleMuted(['Reuters'], 'AP'), ['Reuters', 'AP']);
  assert.deepEqual(toggleMuted(['Reuters', 'AP'], 'reuters'), ['AP']);
});

test('muted publishers are set aside and counted; unnamed stories stay', () => {
  const items = [{ id: 1, source: 'Reuters' }, { id: 2, source: 'AP' }, { id: 3, source: '' }, { id: 4 }];
  const { kept, hidden } = applyMute(items, ['reuters']);
  assert.deepEqual(kept.map(item => item.id), [2, 3, 4]);
  assert.equal(hidden, 1);
  assert.deepEqual(applyMute(items, []), { kept: items, hidden: 0 });
});
