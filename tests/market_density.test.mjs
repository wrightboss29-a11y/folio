import test from 'node:test';
import assert from 'node:assert/strict';
import { readDensity, otherDensity, DENSITY_KEY } from '../src/marketDensity.ts';

const store = value => ({ getItem: key => (key === DENSITY_KEY ? value : null) });

test('only "compact" is accepted; anything else is the comfortable default', () => {
  assert.equal(readDensity(store('compact')), 'compact');
  assert.equal(readDensity(store('comfortable')), 'comfortable');
  assert.equal(readDensity(store('tiny')), 'comfortable');
  assert.equal(readDensity(null), 'comfortable');
  assert.equal(readDensity({ getItem() { throw new Error('blocked'); } }), 'comfortable');
});

test('toggle flips between the two', () => {
  assert.equal(otherDensity('compact'), 'comfortable'); assert.equal(otherDensity('comfortable'), 'compact');
});
