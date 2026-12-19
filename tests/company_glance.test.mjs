import test from 'node:test';
import assert from 'node:assert/strict';
import { companyGlance } from '../src/companyAtAGlanceLogic.ts';

const TZ = 'America/New_York';
const NOW = new Date('2026-03-10T15:00:00Z');
const ev = (id, symbol, occurs_at, source = 'Test source') => ({ id, symbol, kind: 'earnings', title: `Event ${id}`, summary: '', url: '', published_at: '2026-03-01T00:00:00Z', occurs_at, source });
const al = (id, symbol, created_at, read_at = null) => ({ id, symbol, kind: 'price', title: `Alert ${id}`, body: '', url: '', created_at, read_at, snoozed_until: null });
const rule = (id, target_type, target, enabled = 1) => ({ id, kind: 'price_above', target_type, target, enabled, threshold: null });

test('upcoming dates: only this symbol, only future, soonest first, with countdown', () => {
  const events = [
    ev('late', 'AAA', '2026-03-20T21:00:00Z'),
    ev('past', 'AAA', '2026-03-01T21:00:00Z'),
    ev('other', 'BBB', '2026-03-12T21:00:00Z'),
    ev('soon', 'AAA', '2026-03-12T21:00:00Z'),
  ];
  const g = companyGlance('AAA', [], events, [], [], NOW, TZ);
  assert.deepEqual(g.dates.map(d => d.event.id), ['soon', 'late']);
  assert.equal(g.dates[0].countdown, 'In 2 days');
  assert.equal(g.moreDates, 0);
});

test('a date-only event today still counts as upcoming; more than five are summarised', () => {
  const dateOnly = ev('d', 'AAA', '2026-03-10T12:00:00Z', 'Some feed (date only)');
  const many = Array.from({ length: 6 }, (_, i) => ev(`m${i}`, 'AAA', `2026-03-${15 + i}T21:00:00Z`));
  const g = companyGlance('AAA', [], [dateOnly, ...many], [], [], NOW, TZ);
  assert.equal(g.dates.length, 5);
  assert.equal(g.dates[0].event.id, 'd');
  assert.equal(g.moreDates, 2);
});

test('no events gives an empty list, not invented dates', () => {
  const g = companyGlance('AAA', [], [], [], [], NOW, TZ);
  assert.deepEqual(g.dates, []);
  assert.equal(g.moreDates, 0);
});

test('alerts: newest five for the symbol, unread counted over all of its alerts', () => {
  const alerts = [
    ...Array.from({ length: 7 }, (_, i) => al(`a${i}`, 'AAA', `2026-03-0${i + 1}T12:00:00Z`, i < 2 ? '2026-03-09T00:00:00Z' : null)),
    al('b', 'BBB', '2026-03-09T12:00:00Z'),
  ];
  const g = companyGlance('AAA', [], [], alerts, [], NOW, TZ);
  assert.deepEqual(g.alerts.map(a => a.id), ['a6', 'a5', 'a4', 'a3', 'a2']);
  assert.equal(g.alertCount, 7);
  assert.equal(g.unreadAlerts, 5);
});

test('rules: symbol, all-company and group rules apply; others do not; enabled counted', () => {
  const rules = [
    rule('1', 'symbol', 'AAA'), rule('2', 'symbol', 'AAA', 0), rule('3', 'all', ''), rule('4', 'symbol', 'BBB'),
    rule('5', 'group', 'Chips'), rule('6', 'group', 'Banks'),
  ];
  const g = companyGlance('AAA', ['Chips'], [], [], rules, NOW, TZ);
  assert.equal(g.ruleCount, 4);
  assert.equal(g.enabledRules, 3);
  const none = companyGlance('ZZZ', [], [], [], [rule('4', 'symbol', 'BBB')], NOW, TZ);
  assert.equal(none.ruleCount, 0);
});
