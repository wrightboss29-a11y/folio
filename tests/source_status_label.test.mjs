import test from 'node:test';
import assert from 'node:assert/strict';
import { sourceStatusLabel } from '../src/sourceStatusLabel.ts';

test('source status words', () => {
  assert.equal(sourceStatusLabel('ok'), 'Connected');
  assert.equal(sourceStatusLabel('partial'), 'Partly available');
  assert.equal(sourceStatusLabel('weird'), 'weird');
  assert.equal(sourceStatusLabel(undefined), '—');
});
