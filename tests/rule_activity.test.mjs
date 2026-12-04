import test from 'node:test';
import assert from 'node:assert/strict';
import { lastRuleAlert, ruleActivityLines, ruleSkipNote } from '../src/ruleActivityLogic.ts';

const inst = (symbol, changes = {}) => ({ symbol, name: `${symbol} Corp`, groups: ['AI'], status: 'active', verified: true, ...changes });
const alert = (kind, symbol, created_at) => ({ id: `${kind}${symbol}${created_at}`, kind, symbol, created_at });
const rule = (kind, target_type, target = '') => ({ id: 'r', kind, target_type, target, enabled: 1, threshold: null });
const instruments = [inst('NVDA'), inst('AMD', { groups: ['Chips'] }), inst('OLD', { status: 'sold' })];
const alerts = [alert('filing', 'NVDA', '2026-12-01T15:00:00Z'), alert('filing', 'NVDA', '2026-12-03T02:00:00Z'), alert('filing', 'AMD', '2026-12-04T15:00:00Z'), alert('earnings', 'NVDA', '2026-12-04T16:00:00Z')];

test('symbol, group and all rules pick the newest alert of the same kind for their target', () => {
  assert.equal(lastRuleAlert(rule('filing', 'symbol', 'NVDA'), alerts, instruments), '2026-12-03T02:00:00Z');
  assert.equal(lastRuleAlert(rule('filing', 'group', 'AI'), alerts, instruments), '2026-12-03T02:00:00Z');
  assert.equal(lastRuleAlert(rule('filing', 'group', 'Chips'), alerts, instruments), '2026-12-04T15:00:00Z');
  assert.equal(lastRuleAlert(rule('filing', 'all'), alerts, instruments), '2026-12-04T15:00:00Z');
  assert.equal(lastRuleAlert(rule('price_above', 'all'), alerts, instruments), null);
});

test('wording says last alert of this type, in the given time zone, and the empty state names the limit', () => {
  assert.deepEqual(ruleActivityLines(rule('filing', 'symbol', 'NVDA'), alerts, instruments, 'America/New_York'), ['Last SEC filing alert for NVDA: Dec 2, 2026']);
  assert.deepEqual(ruleActivityLines(rule('filing', 'symbol', 'NVDA'), alerts, instruments, 'UTC'), ['Last SEC filing alert for NVDA: Dec 3, 2026']);
  assert.deepEqual(ruleActivityLines(rule('price_below', 'all'), alerts, instruments, 'UTC'), ['No alert of this type in your latest 500 saved alerts']);
  assert.match(ruleActivityLines(rule('filing', 'all'), alerts, instruments, 'UTC')[0], /for any company: Dec 4, 2026$/);
});

test('skipped note matches the service: sold, archived or unverified instruments never alert', () => {
  assert.equal(ruleSkipNote(rule('filing', 'symbol', 'OLD'), instruments), 'Skipped: OLD Corp is sold');
  assert.equal(ruleSkipNote(rule('filing', 'symbol', 'X'), [inst('X', { status: 'archived' })]), 'Skipped: X Corp is archived');
  assert.equal(ruleSkipNote(rule('filing', 'symbol', 'X'), [inst('X', { verified: false })]), 'Skipped: X Corp is unverified');
  assert.equal(ruleSkipNote(rule('filing', 'symbol', 'NVDA'), instruments), null);
  assert.equal(ruleSkipNote(rule('filing', 'symbol', 'NOPE'), instruments), null); // unknown to this list: no claim
  assert.equal(ruleSkipNote(rule('filing', 'group', 'AI'), instruments), null);
  assert.match(ruleSkipNote(rule('filing', 'group', 'AI'), [inst('OLD', { status: 'sold' })]), /^Skipped: every company in AI is sold/);
  assert.equal(ruleSkipNote(rule('macro', 'all'), [inst('OLD', { status: 'sold' })]), null);
  assert.equal(ruleActivityLines(rule('filing', 'symbol', 'OLD'), alerts, instruments, 'UTC').length, 2);
});
