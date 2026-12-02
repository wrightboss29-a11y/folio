import test from 'node:test';
import assert from 'node:assert/strict';
import { filterInboxEvents } from '../src/eventInbox.ts';

const items = [
  { id: 'q', kind: 'filing', title: 'NVDA filed 10-Q', symbol: 'NVDA', source: 'SEC EDGAR', occurs_at: null },
  { id: 'insider', kind: 'filing', title: 'NVDA filed Form 4', symbol: 'NVDA', source: 'SEC EDGAR', occurs_at: null },
  { id: 'release', kind: 'company', title: 'META announces results', symbol: 'META', source: 'Company RSS', occurs_at: null },
  { id: 'publisher', kind: 'news', title: 'Chip sector roundup', symbol: 'NVDA', source: 'Publisher news', occurs_at: null },
  { id: 'calendar', kind: 'earnings', title: 'NVDA earnings', symbol: 'NVDA', source: 'Folio', occurs_at: '2026-10-28T20:00:00Z' },
];

test('key updates reduce routine filing and broad publisher noise while keeping evidence accessible', () => {
  assert.deepEqual(filterInboxEvents(items, 'key').map(x => x.id), ['q', 'release']);
  assert.equal(filterInboxEvents(items, 'all').length, 4);
  assert.deepEqual(filterInboxEvents(items, 'insider').map(x => x.id), ['insider']);
});

test('search includes sources and excludes calendar dates from the evidence inbox', () => {
  assert.deepEqual(filterInboxEvents(items, 'all', 'publisher').map(x => x.id), ['publisher']);
  assert.deepEqual(filterInboxEvents(items, 'all', '2026').map(x => x.id), []);
});
