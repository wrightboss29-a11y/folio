import test from 'node:test';
import assert from 'node:assert/strict';
import { normalizedOverlay } from '../src/chartCompare.ts';

// Test-only numbers, not market data.
const shown = [{ date: '2026-12-01', close: 100 }, { date: '2026-12-02', close: 110 }, { date: '2026-12-03', close: 105 }, { date: '2026-12-04', close: 120 }];

test('both lines start together and the other line keeps its own percentage moves', () => {
  const other = [{ date: '2026-12-01', close: 50 }, { date: '2026-12-02', close: 55 }, { date: '2026-12-03', close: 52.5 }, { date: '2026-12-04', close: 60 }];
  assert.deepEqual(normalizedOverlay(shown, other), [100, 110, 105, 120]);
  const flat = other.map(bar => ({ ...bar, close: 50 }));
  assert.deepEqual(normalizedOverlay(shown, flat), [100, 100, 100, 100]);
});

test('missing days stay gaps and the start moves to the first shared day', () => {
  const other = [{ date: '2026-12-02T00:00:00Z', close: 20 }, { date: '2026-12-04', close: 22 }];
  assert.deepEqual(normalizedOverlay(shown, other), [null, 110, null, 121]);
});

test('no overlap or unusable closes draw nothing', () => {
  assert.deepEqual(normalizedOverlay(shown, []), [null, null, null, null]);
  assert.deepEqual(normalizedOverlay(shown, [{ date: '2026-12-01', close: 0 }, { date: '2026-12-02', close: NaN }]), [null, null, null, null]);
  assert.deepEqual(normalizedOverlay([], [{ date: '2026-12-01', close: 5 }]), []);
});
