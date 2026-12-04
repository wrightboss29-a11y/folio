import test from 'node:test';
import assert from 'node:assert/strict';
import { timezoneNames } from '../src/timezoneList.ts';

test('timezone suggestions never throw', () => {
  assert.ok(timezoneNames().includes('America/New_York'));
  assert.deepEqual(timezoneNames({}), []);
  assert.deepEqual(timezoneNames({ supportedValuesOf: () => { throw new Error('x'); } }), []);
  assert.deepEqual(timezoneNames({ supportedValuesOf: () => ['A/B', '', 3] }), ['A/B']);
});
