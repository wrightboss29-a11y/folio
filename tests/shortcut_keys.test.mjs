import test from 'node:test';
import assert from 'node:assert/strict';
import { GO_TO_KEYS } from '../src/shortcutKeys.ts';

test('go-to keys avoid the list keys used inside News and the alert inbox', () => {
  for (const reserved of ['j', 'k', 's', 'm']) assert.equal(GO_TO_KEYS[reserved], undefined);
  assert.equal(GO_TO_KEYS.t, 'Technicals');
  assert.equal(new Set(Object.values(GO_TO_KEYS)).size, Object.keys(GO_TO_KEYS).length);
});
