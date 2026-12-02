import test from 'node:test';
import assert from 'node:assert/strict';
import { readView, viewForKey, wallPages, nextWallPage, wallRequested, VIEW_PANELS, VIEW_KEY } from '../src/marketScreenPrefs.ts';

const store = value => ({ getItem: key => (key === VIEW_KEY ? value : null) });

test('saved view is validated; unknown or missing values fall back to the calm Overview', () => {
  assert.equal(readView(store('movers')), 'movers');
  assert.equal(readView(store('all')), 'all');
  assert.equal(readView(store('<script>')), 'overview');
  assert.equal(readView(store(null)), 'overview');
  assert.equal(readView(null), 'overview');
  assert.equal(readView({ getItem() { throw new Error('blocked'); } }), 'overview');
});

test('number keys map to views', () => {
  assert.equal(viewForKey('1'), 'overview'); assert.equal(viewForKey('4'), 'all');
  assert.equal(viewForKey('5'), null); assert.equal(viewForKey('0'), null); assert.equal(viewForKey('x'), null);
});

test('overview keeps the requested priority: sector breakdown, movers, news, alerts, upcoming', () => {
  assert.deepEqual(VIEW_PANELS.overview, ['breakdown', 'winners', 'losers', 'news', 'alerts', 'events']);
});

test('wall pages skip panels with nothing to show and never come back empty', () => {
  const all = { breakdown: true, winners: true, losers: true, active: true, hourly: false, news: true, alerts: false, events: true, heatmap: true };
  assert.deepEqual(wallPages(all), [['breakdown'], ['winners', 'losers'], ['active'], ['news'], ['events'], ['heatmap']]);
  assert.deepEqual(wallPages({}), [['breakdown']]);
});

test('page index wraps in both directions and survives a shorter list', () => {
  assert.equal(nextWallPage(2, 3), 0); assert.equal(nextWallPage(0, 3, -1), 2); assert.equal(nextWallPage(9, 0), 0);
});

test('wall mode comes only from wall=1', () => {
  assert.equal(wallRequested('?view=screen&wall=1'), true);
  assert.equal(wallRequested('?view=screen'), false);
  assert.equal(wallRequested('?view=screen&wall=yes'), false);
});
