import test from 'node:test';
import assert from 'node:assert/strict';
import { eventDateGaps } from '../src/eventDateGapsLogic.ts';

const TZ = 'America/New_York';
const NOW = new Date('2026-03-10T15:00:00Z');
const inst = (symbol, status = 'watching', verified = true) => ({ symbol, name: symbol + ' Inc', groups: [], status, verified });
const ev = (symbol, occurs_at) => ({ id: symbol + occurs_at, symbol, kind: 'earnings', title: 't', summary: '', url: '', published_at: '2026-03-01T00:00:00Z', occurs_at, source: 'Test source' });

test('lists verified watching companies without an upcoming event, sorted', () => {
  const instruments = [inst('CCC'), inst('AAA'), inst('BBB'), inst('SOLD', 'sold'), inst('ARCH', 'archived'), inst('UNV', 'watching', false)];
  const events = [ev('BBB', '2026-03-20T21:00:00Z')];
  const r = eventDateGaps(instruments, events, NOW, TZ);
  assert.equal(r.watched, 3);
  assert.deepEqual(r.missing.map(i => i.symbol), ['AAA', 'CCC']);
});

test('a past event does not count as a saved upcoming date', () => {
  const r = eventDateGaps([inst('AAA')], [ev('AAA', '2026-03-01T21:00:00Z')], NOW, TZ);
  assert.deepEqual(r.missing.map(i => i.symbol), ['AAA']);
});

test('real empty state: every watched company has a date', () => {
  const r = eventDateGaps([inst('AAA'), inst('BBB')], [ev('AAA', '2026-03-12T21:00:00Z'), ev('BBB', '2026-03-13T21:00:00Z')], NOW, TZ);
  assert.equal(r.watched, 2);
  assert.deepEqual(r.missing, []);
});

test('no watched companies gives zero, not a list of gaps', () => {
  const r = eventDateGaps([inst('SOLD', 'sold')], [], NOW, TZ);
  assert.equal(r.watched, 0);
  assert.deepEqual(r.missing, []);
});
