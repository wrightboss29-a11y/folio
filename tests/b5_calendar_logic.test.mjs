import { test } from 'node:test';
import assert from 'node:assert/strict';
import { agendaDays, agendaText, eventsCsv } from '../src/b5-calendar-logic.ts';

const ev = (id, occurs_at, extra = {}) => ({ id, symbol: 'TEST', kind: 'earnings', title: id, url: 'https://example.com/' + id, published_at: '2026-06-01', occurs_at, source: 'TEST fixture', summary: '', ...extra });

test('agenda groups by local day inside the window', () => {
  const groups = agendaDays([ev('late', '2026-06-03T02:00:00Z'), ev('first', '2026-06-01T14:00:00Z'), ev('far', '2026-06-20T14:00:00Z'), ev('bad', 'x')], '2026-06-01', 7, 'America/New_York');
  assert.deepEqual(groups.map(g => [g.day, g.events.map(e => e.id)]), [['2026-06-01', ['first']], ['2026-06-02', ['late']]]);
  assert.match(agendaText(groups, 'America/New_York'), /^2026-06-01\n  - TEST: first/);
  assert.equal(agendaText([], 'America/New_York'), 'No saved dated events in this window.');
});

test('events CSV guards formulas and marks date-only rows', () => {
  const csv = eventsCsv([ev('=HYPERLINK()', '2026-06-01T14:00:00Z'), ev('fomc', '2026-06-17T04:00:00Z', { source: 'Federal Reserve FOMC Calendar' })], 'America/New_York');
  assert.match(csv, /"'=HYPERLINK\(\)"/);
  assert.match(csv, /"2026-06-17","date only"/);
  assert.match(csv, /"2026-06-01","10:00 AM"/);
});
