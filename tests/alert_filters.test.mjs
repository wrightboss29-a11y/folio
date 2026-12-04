import test from 'node:test';
import assert from 'node:assert/strict';
import { filterAlerts, markableVisibleAlertIds } from '../src/alertFilters.ts';

const item = (id, kind, changes = {}) => ({ id, kind, symbol:'NVDA', title:`${id} headline`, body:'Source text', read_at:null, snoozed_until:null, ...changes });
const alerts = [
  item('prior', 'company'),
  item('result', 'company_results', { body:'Headline topics: Earnings and guidance, Dividends and capital actions. Review the original release for context.\nIssuer text' }),
  item('filing', 'filing', { read_at:'2026-10-20T00:00:00Z' }),
  item('snoozed', 'daily_move', { snoozed_until:'2099-01-01T00:00:00Z' }),
  item('macro', 'macro', { symbol:'MACRO' }),
];

test('focused views include overlapping tagged topics while older untagged releases remain in the company view', () => {
  assert.deepEqual(filterAlerts(alerts, 'company').map(a=>a.id), ['prior', 'result']);
  assert.deepEqual(filterAlerts(alerts, 'company_results').map(a=>a.id), ['result']);
  assert.deepEqual(filterAlerts(alerts, 'company_capital').map(a=>a.id), ['result']);
  assert.deepEqual(filterAlerts(alerts, 'company_deals').map(a=>a.id), []);
});

test('unread includes snoozed alerts and category search is case insensitive and literal', () => {
  assert.deepEqual(filterAlerts(alerts, 'unread').map(a=>a.id), ['prior', 'result', 'snoozed', 'macro']);
  assert.deepEqual(filterAlerts(alerts, 'filing', 'NVDA').map(a=>a.id), ['filing']);
  assert.deepEqual(filterAlerts(alerts, 'technical', 'snoozed').map(a=>a.id), ['snoozed']);
  assert.deepEqual(filterAlerts(alerts, 'all', '[.*]').map(a=>a.id), []);
});

test('source text in a generic release cannot impersonate the app-generated topic prefix', () => {
  const forged = item('forged', 'company', { body:'Headline topics: Earnings and guidance. Review the original release for context.' });
  assert.deepEqual(filterAlerts([forged], 'company_results'), []);
});

test('bulk read targets only visible unread alerts whose snooze has expired', () => {
  const visible = filterAlerts(alerts, 'unread', 'NVDA');
  assert.deepEqual(markableVisibleAlertIds(visible, Date.parse('2026-10-26T12:00:00Z')), ['prior', 'result']);
  assert.deepEqual(markableVisibleAlertIds(filterAlerts(alerts, 'company_results'), Date.parse('2026-10-26T12:00:00Z')), ['result']);
  assert.deepEqual(markableVisibleAlertIds([item('bad-date', 'company', { snoozed_until:'invalid' })]), []);
});

test('tagged company developments group the focused types without including generic releases', () => {
 assert.deepEqual(filterAlerts(alerts,'company_focus').map(a=>a.id),['result']);
 assert.deepEqual(filterAlerts(alerts,'company_focus','NVDA').map(a=>a.id),['result']);
});

test('saved historical issuer headline hints are searchable without changing their original alert kind', () => {
 const old=item('historic','company',{headline_topics:['company_deals','company_ai_infrastructure']});
 assert.deepEqual(filterAlerts([old],'company_focus').map(a=>a.id),['historic']);
 assert.deepEqual(filterAlerts([old],'company_deals').map(a=>a.id),['historic']);
 assert.deepEqual(filterAlerts([old],'company_results'),[]);
});

test('the price and technical filter includes the Bollinger band alerts', () => {
  const list = ['macd_bearish_cross', 'bb_upper_cross', 'bb_lower_cross', 'sma20_cross', 'company'].map((kind, n) => item(`k${n}`, kind));
  assert.deepEqual(filterAlerts(list, 'technical').map(a => a.kind), ['macd_bearish_cross', 'bb_upper_cross', 'bb_lower_cross', 'sma20_cross']);
});
