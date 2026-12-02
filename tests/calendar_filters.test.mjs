import test from 'node:test';
import assert from 'node:assert/strict';
import { defaultCalendarPreferences, filterCalendarEvents, isUpcomingCalendarEvent, readCalendarPreferences } from '../src/calendarFilters.ts';

const instrument = (symbol, changes = {}) => ({ symbol, name: symbol, groups: ['Compute'], verified: true, status: 'watching', position: null, ...changes });
const instruments = [
  instrument('NVDA', { name: 'NVIDIA', tracking: { role: 'reported_core' } }),
  instrument('META', { groups: ['Enterprise'], position: { quantity: 0.5 } }),
  instrument('NEBX', { tracking: { role: 'reported_tactical', underlying: 'NBIS' } }),
  instrument('SOLD', { status: 'sold', position: { quantity: 2 } }),
  instrument('UNVERIFIED', { verified: false }),
];
const event = (symbol, changes = {}) => ({ id: symbol, symbol, kind: 'earnings', title: `${symbol} quarterly update`, summary: '', source: 'Issuer calendar', occurs_at: '2026-11-02T20:00:00Z', ...changes });
const events = [...['NVDA', 'META', 'NBIS', 'NEBX', 'SOLD', 'UNVERIFIED'].map(symbol => event(symbol)), event('MACRO', { kind: 'macro' }), event('FED', { source: 'Federal Reserve FOMC Calendar', kind: 'macro' })];
const categories = ['earnings', 'company', 'economic', 'fed', 'other'];
const select = (changes, items = events, types = categories) => filterCalendarEvents(items, instruments, { ...defaultCalendarPreferences, ...changes }, types).map(item => item.id);

test('entered holdings never infer ownership from snapshot roles, sold names, or verification gaps', () => {
  assert.deepEqual(select({ scope: 'owned', includeMarket: false }), ['META']);
  assert.deepEqual(select({ scope: 'core', includeMarket: false }), ['NBIS', 'NEBX', 'NVDA']);
});

test('tracking groups and selected leveraged funds include their underlying issuer dates', () => {
  assert.deepEqual(select({ scope: 'group', group: 'Compute', includeMarket: false }), ['NBIS', 'NEBX', 'NVDA']);
  assert.deepEqual(select({ scope: 'company', company: 'NEBX', includeMarket: false }), ['NBIS', 'NEBX']);
  assert.deepEqual(select({ scope: 'group', group: 'Missing', includeMarket: false }), []);
  assert.deepEqual(select({ scope: 'company', company: 'SOLD', includeMarket: false }), []);
});

test('market dates are an independent choice and still respect category and search filters', () => {
  assert.deepEqual(select({ scope: 'owned' }), ['FED', 'MACRO', 'META']);
  assert.deepEqual(select({ scope: 'owned' }, events, ['earnings']), ['META']);
  assert.deepEqual(select({ scope: 'owned', query: 'Federal Reserve' }), ['FED']);
  assert.deepEqual(select({ scope: 'owned', query: 'Federal Reserve', includeMarket: false }), []);
});

test('search supports company names and literal punctuation without admitting undated stories', () => {
  assert.deepEqual(select({ query: 'nvidia', includeMarket: false }), ['NVDA']);
  const stories = [event('NVDA', { title: 'Progress [phase 2] 100%' }), event('META'), event('META', { id: 'undated', occurs_at: null })];
  assert.deepEqual(select({ query: '[phase 2] 100%' }, stories), ['NVDA']);
  assert.deepEqual(select({}, stories).sort(), ['META', 'NVDA']);
});

test('event ordering uses actual instants across timezone offsets and ignores invalid dates', () => {
  assert.deepEqual(select({}, [event('META', { occurs_at: '2026-11-02T14:00:00-05:00' }), event('NVDA', { occurs_at: '2026-11-02T18:30:00Z' }), event('NBIS', { occurs_at: 'unknown' })]), ['NVDA', 'META']);
});

test('upcoming agenda hides elapsed timed events while retaining today’s date-only events', () => {
  const moment = new Date(2026, 9, 24, 18);
  assert.equal(isUpcomingCalendarEvent(event('NVDA', { occurs_at: new Date(2026, 9, 24, 10).toISOString() }), moment), false);
  assert.equal(isUpcomingCalendarEvent(event('NVDA', { occurs_at: new Date(2026, 9, 24, 19).toISOString() }), moment), true);
  assert.equal(isUpcomingCalendarEvent(event('NVDA', { source: 'Issuer calendar (date only)', occurs_at: new Date(2026, 9, 24, 0).toISOString() }), moment), true);
  assert.equal(isUpcomingCalendarEvent(event('NVDA', { source: 'Issuer calendar (date only)', occurs_at: new Date(2026, 9, 23, 12).toISOString() }), moment), false);
  assert.equal(isUpcomingCalendarEvent(event('NVDA', { occurs_at: null }), moment), false);
});

test('saved preferences recover from malformed state while preserving explicit empty filters and market opt-out', () => {
  assert.deepEqual(readCalendarPreferences(null), defaultCalendarPreferences);
  assert.deepEqual(readCalendarPreferences([]), defaultCalendarPreferences);
  const saved = readCalendarPreferences({ scope: 'company', company: 'NEBX', group: '', includeMarket: false, view: 'agenda', agendaIncludePast: true, query: 'q'.repeat(500) });
  assert.equal(saved.scope, 'company'); assert.equal(saved.company, 'NEBX'); assert.equal(saved.includeMarket, false); assert.equal(saved.view, 'agenda'); assert.equal(saved.query.length, 200);
  assert.equal(saved.agendaIncludePast, true);
  assert.equal(readCalendarPreferences({ scope: 'invalid', includeMarket: 'false', view: 'invalid' }).includeMarket, true);
});
