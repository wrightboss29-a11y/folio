import test from 'node:test';
import assert from 'node:assert/strict';
import { startVisibleInterval } from '../src/visibleInterval.ts';

function fakeDoc() {
  const listeners = new Set();
  return {
    visibilityState: 'visible',
    addEventListener: (_type, fn) => listeners.add(fn),
    removeEventListener: (_type, fn) => listeners.delete(fn),
    set(state) { this.visibilityState = state; listeners.forEach(fn => fn()); },
    count: () => listeners.size,
  };
}

test('polls while visible, skips while hidden, catches up once on return', t => {
  t.mock.timers.enable({ apis: ['setInterval'] });
  const doc = fakeDoc();
  let runs = 0;
  const stop = startVisibleInterval(() => { runs++; }, 1000, doc);
  t.mock.timers.tick(2000);
  assert.equal(runs, 2);
  doc.set('hidden');
  t.mock.timers.tick(5000);
  assert.equal(runs, 2);
  doc.set('visible');
  assert.equal(runs, 3);
  doc.set('hidden'); doc.set('visible');
  assert.equal(runs, 3, 'no catch-up when nothing was skipped');
  stop();
});

test('cleanup stops the timer and removes the listener', t => {
  t.mock.timers.enable({ apis: ['setInterval'] });
  const doc = fakeDoc();
  let runs = 0;
  const stop = startVisibleInterval(() => { runs++; }, 1000, doc);
  stop();
  t.mock.timers.tick(5000);
  assert.equal(runs, 0);
  assert.equal(doc.count(), 0);
});
