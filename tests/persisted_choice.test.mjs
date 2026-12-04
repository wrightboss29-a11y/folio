import test from 'node:test';
import assert from 'node:assert/strict';
import { oneOf, readChoice } from '../src/persistedChoice.ts';

const store = (v) => ({ getItem: () => v });
const valid = oneOf(['all', 'priced']);

test('a saved valid choice is restored', () => assert.equal(readChoice(store('"priced"'), 'k', valid, 'all'), 'priced'));
test('missing, corrupt or no-longer-valid values give the default', () => {
  assert.equal(readChoice(store(null), 'k', valid, 'all'), 'all');
  assert.equal(readChoice(store('{oops'), 'k', valid, 'all'), 'all');
  assert.equal(readChoice(store('"gone"'), 'k', valid, 'all'), 'all');
  assert.equal(readChoice(undefined, 'k', valid, 'all'), 'all');
  assert.equal(readChoice({ getItem() { throw new Error('blocked'); } }, 'k', valid, 'all'), 'all');
});
