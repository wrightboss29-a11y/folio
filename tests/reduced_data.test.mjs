import test from 'node:test';
import assert from 'node:assert/strict';
import { readDataMode, reducedDataActive, nextDataMode, refreshEvery, DATA_MODE_KEY } from '../src/reducedData.ts';

const store = value => ({ getItem: key => (key === DATA_MODE_KEY ? value : null) });

test('saved mode is validated and falls back to automatic', () => {
  assert.equal(readDataMode(store('on')), 'on');
  assert.equal(readDataMode(store('off')), 'off');
  assert.equal(readDataMode(store('<b>')), 'auto');
  assert.equal(readDataMode(store(null)), 'auto');
  assert.equal(readDataMode(null), 'auto');
  assert.equal(readDataMode({ getItem() { throw new Error('blocked'); } }), 'auto');
});

test('automatic follows the browser Save-Data hint; on and off do not', () => {
  assert.equal(reducedDataActive('auto', true), true);
  assert.equal(reducedDataActive('auto', false), false);
  assert.equal(reducedDataActive('on', false), true);
  assert.equal(reducedDataActive('off', true), false);
});

test('modes cycle and intervals stretch only when reduced', () => {
  assert.equal(nextDataMode('auto'), 'on'); assert.equal(nextDataMode('on'), 'off'); assert.equal(nextDataMode('off'), 'auto');
  assert.equal(refreshEvery(10000, false), 10000); assert.equal(refreshEvery(10000, true), 30000);
});
