import test from 'node:test';
import assert from 'node:assert/strict';
import { tallyByCompany, dayInZone } from '../src/alertsByCompanyLogic.ts';

const a = (symbol, created_at, read = false) => ({ id: symbol + created_at, symbol, kind: 'price', title: '', body: '', url: '', created_at, read_at: read ? created_at : null, snoozed_until: null });

test('macro reminders are not a company', () => {
  const t = tallyByCompany([a('MACRO', '2026-01-02T12:00:00Z'), a('AAPL', '2026-01-03T12:00:00Z')]);
  assert.deepEqual(t.rows.map(r => r.symbol), ['AAPL']);
  assert.equal(t.noSymbol, 1);
});
test('groups by symbol, sorts by count, skips alerts with no symbol', () => {
  const t = tallyByCompany([a('AAPL', '2026-01-02T12:00:00Z'), a('msft', '2026-01-03T12:00:00Z', true), a('AAPL', '2026-01-04T12:00:00Z', true), a('', '2026-01-01T12:00:00Z'), a('MSFT', '2026-01-05T12:00:00Z')], 'America/New_York');
  assert.deepEqual(t.rows.map(r => [r.symbol, r.total, r.unread]), [['AAPL', 2, 1], ['MSFT', 2, 1]]);
  assert.equal(t.noSymbol, 1);
  assert.equal(t.shown, 5);
  assert.equal(t.rows[0].last, 'Jan 4, 2026');
  assert.equal(t.oldest, 'Jan 1, 2026');
});

test('limits to 8 companies and shows dates in the given zone', () => {
  const many = Array.from({ length: 12 }, (_, i) => a('S' + String(i).padStart(2, '0'), '2026-03-01T02:30:00Z'));
  assert.equal(tallyByCompany(many, 'UTC').rows.length, 8);
  assert.equal(dayInZone('2026-03-01T02:30:00Z', 'America/New_York'), 'Feb 28, 2026');
  assert.equal(dayInZone('2026-03-01T02:30:00Z', 'Asia/Tokyo'), 'Mar 1, 2026');
});

test('empty and unreadable input stay explicit', () => {
  assert.deepEqual(tallyByCompany([], 'UTC'), { rows: [], shown: 0, noSymbol: 0, oldest: null });
  const t = tallyByCompany([a('AAPL', 'not a date')], 'UTC');
  assert.equal(t.rows[0].last, null);
  assert.equal(dayInZone('x', 'UTC'), null);
});
