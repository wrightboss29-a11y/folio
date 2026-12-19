import test from 'node:test';
import assert from 'node:assert/strict';
import { cleanPinned, readPinned, togglePinned, resolvePinned, MAX_PINNED, PINNED_KEY } from '../src/marketPinned.ts';

const store = value => ({ getItem: key => (key === PINNED_KEY ? value : null) });

test('saved pins are validated, upper-cased, de-duplicated and limited', () => {
  assert.deepEqual(readPinned(store('["aapl","AAPL"," msft ","<x>",5,"BRK.B"]')), ['AAPL', 'MSFT', 'BRK.B']);
  assert.deepEqual(readPinned(store('not json')), []);
  assert.deepEqual(readPinned(store('{"a":1}')), []);
  assert.deepEqual(readPinned(null), []);
  assert.equal(cleanPinned(Array.from({ length: 30 }, (_, i) => `T${i}`)).length, MAX_PINNED);
});

test('toggle adds, removes and respects the limit', () => {
  assert.deepEqual(togglePinned(['AAPL'], 'msft'), ['AAPL', 'MSFT']);
  assert.deepEqual(togglePinned(['AAPL', 'MSFT'], 'aapl'), ['MSFT']);
  const full = Array.from({ length: MAX_PINNED }, (_, i) => `T${i}`);
  assert.deepEqual(togglePinned(full, 'NEW'), full);
});

test('only tracked symbols are shown; the rest are reported, not invented', () => {
  const tracked = [{ symbol: 'AAPL' }, { symbol: 'MSFT' }];
  assert.deepEqual(resolvePinned(['MSFT', 'GONE', 'AAPL'], tracked), { shown: [{ symbol: 'MSFT' }, { symbol: 'AAPL' }], missing: ['GONE'] });
});
