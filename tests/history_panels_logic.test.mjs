import test from 'node:test';
import assert from 'node:assert/strict';
import { appendPage, cleanTicker, eventHistoryPath, fmtCost, fmtDay, fmtQuantity, readEventPage, readRemoved } from '../src/historyPanelsLogic.ts';

test('ticker filter matches the service rule', () => {
  assert.equal(cleanTicker('  brk.b '), 'BRK.B');
  assert.equal(cleanTicker(''), '');
  assert.equal(cleanTicker('-AAPL'), null);
  assert.equal(cleanTicker('A B'), null);
});

test('history path sends both cursor parts and only known params', () => {
  const p = new URL('http://x' + eventHistoryPath('AAPL', { before_published_at: '2026-01-02T00:00:00Z', before_id: 'e&1' }, 10));
  assert.equal(p.pathname, '/api/events/history');
  assert.deepEqual(Object.fromEntries(p.searchParams), { limit: '10', symbol: 'AAPL', before_published_at: '2026-01-02T00:00:00Z', before_id: 'e&1' });
  assert.equal(eventHistoryPath('', null), '/api/events/history?limit=25');
});

test('event pages fail soft and dedupe across pages', () => {
  assert.equal(readEventPage(null), null);
  assert.equal(readEventPage({ events: 'x' }), null);
  const page = readEventPage({ events: [{ id: 'a', title: 'A' }, null], has_more: true, next: null });
  assert.equal(page.events.length, 1);
  assert.equal(page.has_more, false); // no usable cursor means no Load older
  assert.deepEqual(appendPage([{ id: 'a' }], [{ id: 'a' }, { id: 'b' }]).map(e => e.id), ['a', 'b']);
});

test('removed holdings read and format without inventing values', () => {
  assert.equal(readRemoved({}), null);
  assert.deepEqual(readRemoved({ removed: [{ symbol: 'MSFT' }, 3] }), [{ symbol: 'MSFT' }]);
  assert.equal(fmtQuantity(1234.5), '1,234.5');
  assert.equal(fmtQuantity(null), '—');
  assert.equal(fmtCost(12.5), '$12.50');
  assert.equal(fmtCost(undefined), '—');
  assert.equal(fmtDay('2026-11-30T10:00:00Z', 'America/New_York'), '2026-11-30');
  assert.equal(fmtDay('2026-12-03T02:00:00Z', 'America/New_York'), '2026-12-02');
  assert.equal(fmtDay('2026-12-03', 'America/New_York'), '2026-12-03');
  assert.equal(fmtDay(''), '—');
});

test('signedPercent shows a rounded-to-zero move without a sign', async () => {
  const { signedPercent } = await import('../src/panelFormat.ts');
  assert.equal(signedPercent(-0.004), '0.00%');
  assert.equal(signedPercent(0.004), '0.00%');
  assert.equal(signedPercent(-0.006), '-0.01%');
  assert.equal(signedPercent(1.234), '+1.23%');
  assert.equal(signedPercent(null), '—');
});
