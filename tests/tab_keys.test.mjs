import test from 'node:test';
import assert from 'node:assert/strict';
import { nextTabIndex } from '../src/tabKeys.ts';

test('arrow keys move between tabs and wrap at both ends', () => {
  assert.equal(nextTabIndex('ArrowRight', 0, 4), 1);
  assert.equal(nextTabIndex('ArrowRight', 3, 4), 0);
  assert.equal(nextTabIndex('ArrowLeft', 0, 4), 3);
  assert.equal(nextTabIndex('ArrowDown', 1, 4), 2);
  assert.equal(nextTabIndex('Home', 2, 4), 0);
  assert.equal(nextTabIndex('End', 0, 4), 3);
});

test('other keys, or focus outside the tabs, leave the selection alone', () => {
  assert.equal(nextTabIndex('Enter', 1, 4), null);
  assert.equal(nextTabIndex('ArrowRight', -1, 4), null);
  assert.equal(nextTabIndex('ArrowRight', 0, 0), null);
});
