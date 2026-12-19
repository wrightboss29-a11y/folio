import test from 'node:test';
import assert from 'node:assert/strict';
import { findDuplicateRule, hasThreshold, parseThreshold } from '../src/ruleEditLogic.ts';

test('threshold ranges match the service', () => {
  assert.deepEqual(parseThreshold('rsi_below', '25'), { value: 25 });
  assert.ok('error' in parseThreshold('rsi_above', '101'));
  assert.ok('error' in parseThreshold('price_above', '-1'));
  assert.deepEqual(parseThreshold('drawdown', '-20'), { value: -20 });
  assert.ok('error' in parseThreshold('drawdown', '5'));
  assert.ok('error' in parseThreshold('price_above', ''));
  assert.ok('error' in parseThreshold('price_above', 'abc'));
  assert.ok(hasThreshold('volume') && !hasThreshold('filing'));
});

test('duplicates ignore the rule itself and compare signal, target and threshold', () => {
  const rules = [{ id: 'a', kind: 'price_above', target_type: 'symbol', target: 'NVDA', threshold: 150 }, { id: 'b', kind: 'filing', target_type: 'all', target: '', threshold: null }];
  assert.equal(findDuplicateRule(rules, { kind: 'price_above', target_type: 'symbol', target: 'NVDA', threshold: 150 })?.id, 'a');
  assert.equal(findDuplicateRule(rules, { id: 'a', kind: 'price_above', target_type: 'symbol', target: 'NVDA', threshold: 150 }), undefined);
  assert.equal(findDuplicateRule(rules, { kind: 'price_above', target_type: 'symbol', target: 'NVDA', threshold: 160 }), undefined);
  assert.equal(findDuplicateRule(rules, { kind: 'price_above', target_type: 'symbol', target: 'AMD', threshold: 150 }), undefined);
  assert.equal(findDuplicateRule(rules, { kind: 'filing', target_type: 'all', target: '', threshold: null })?.id, 'b');
});
