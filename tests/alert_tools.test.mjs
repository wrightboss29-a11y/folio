import test from 'node:test';
import assert from 'node:assert/strict';
import { alertsToCsv, groupAlertsByDay, moveSelection, nextMarketOpen, pushTestMessage, snoozeHours, unreadByFilter, isTypingTarget } from '../src/alertTools.ts';

const alert = (id, changes = {}) => ({ id, kind: 'company', symbol: 'NVDA', title: `${id} title`, body: 'text', url: 'https://example.com/a', created_at: '2026-12-02T15:00:00Z', read_at: null, snoozed_until: null, ...changes });
const et = ms => new Date(ms).toLocaleString('en-US', { timeZone: 'America/New_York', weekday: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });

test('next market open is a weekday 9:30 New York, in winter and summer time', () => {
  assert.match(et(nextMarketOpen(Date.parse('2026-12-02T20:00:00Z'))), /Thu.*09:30/);   // Wednesday afternoon
  assert.match(et(nextMarketOpen(Date.parse('2026-12-04T22:00:00Z'))), /Mon.*09:30/);   // Friday evening skips the weekend
  assert.match(et(nextMarketOpen(Date.parse('2026-12-02T10:00:00Z'))), /Wed.*09:30/);   // before the open, same day
  assert.match(et(nextMarketOpen(Date.parse('2026-07-01T20:00:00Z'))), /Thu.*09:30/);   // daylight time
});

test('snooze presets give hours the service accepts', () => {
  const now = Date.parse('2026-12-04T22:00:00Z');
  assert.equal(snoozeHours('hour', now), 1);
  assert.equal(snoozeHours('week', now), 168);
  const open = snoozeHours('open', now);
  assert.ok(open > 64 && open < 65, String(open));
});

test('csv quotes fields, keeps missing values empty and neutralises formulas', () => {
  const csv = alertsToCsv([alert('a', { title: '=HYPERLINK("x")', body: 'say "hi", ok\nnext', read_at: null, url: '' }), alert('b', { title: '-5% move', symbol: '@x' })]);
  const lines = csv.split('\r\n');
  assert.equal(lines[0], '"Symbol","Type","Title","Details","Created","Read","Snoozed until","Source link"');
  assert.ok(lines[1].includes(`"'=HYPERLINK(""x"")"`));
  assert.ok(csv.includes('"say ""hi"", ok\nnext"'));
  assert.ok(lines[1].endsWith(',"","",""'));
  assert.ok(lines[2].startsWith(`"'@x"`) && lines[2].includes(`"'-5% move"`));
  assert.ok(csv.endsWith('\r\n'));
});

test('unread counts per filter ignore read alerts', () => {
  const counts = unreadByFilter([alert('a'), alert('b', { read_at: '2026-12-02T16:00:00Z' }), alert('c', { kind: 'filing', title: 'NVDA filed 8-K' })]);
  assert.equal(counts.all, 2); assert.equal(counts.company, 1); assert.equal(counts.filing, 1);
});

test('alerts group by calendar day in the given zone', () => {
  const groups = groupAlertsByDay([alert('a'), alert('b', { created_at: '2026-12-02T02:00:00Z' }), alert('c', { created_at: '2026-12-01T20:00:00Z' }), alert('d', { created_at: 'junk' })], 'America/New_York');
  assert.deepEqual(groups.map(g => [g.day, g.alerts.map(a => a.id)]), [['2026-12-02', ['a']], ['2026-12-01', ['b', 'c']], ['Unknown date', ['d']]]);
});

test('j/k selection stays in range and ignores typing targets', () => {
  const ids = ['a', 'b', 'c'];
  assert.equal(moveSelection(ids, null, 1), 'a');
  assert.equal(moveSelection(ids, null, -1), 'c');
  assert.equal(moveSelection(ids, 'c', 1), 'c');
  assert.equal(moveSelection(ids, 'b', -1), 'a');
  assert.equal(moveSelection(ids, 'gone', 1), 'a');
  assert.equal(moveSelection([], 'a', 1), null);
  assert.ok(isTypingTarget({ tagName: 'INPUT' }) && !isTypingTarget({ tagName: 'BUTTON' }) && !isTypingTarget(null));
});

test('push test message never claims delivery', () => {
  assert.match(pushTestMessage({ queued: true, delivered: false, blockers: [] }), /delivery is not confirmed/);
  assert.match(pushTestMessage({ queued: true, delivered: false, blockers: ['Quiet hours are active.'] }), /will not be sent yet: Quiet hours are active\./);
  assert.match(pushTestMessage(undefined), /did not confirm/);
});
