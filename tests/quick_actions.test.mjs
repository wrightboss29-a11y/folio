import test from 'node:test';
import assert from 'node:assert/strict';
import { matchActions, normalizeSearch } from '../src/quickActionsLogic.ts';

const actions = [
  { id: 'holding', title: 'Add or update a holding', detail: 'Enter shares and cost', keywords: 'position portfolio' },
  { id: 'theme', title: 'Switch light or dark theme', detail: 'Changes this device only', keywords: 'appearance' },
  { id: 'rule', title: 'Create an alert rule', detail: 'Choose a signal and threshold' },
];

test('every typed word must match, ignoring case and accents', () => {
  assert.deepEqual(matchActions(actions, 'DARK').map(a => a.id), ['theme']);
  assert.deepEqual(matchActions(actions, 'add holding').map(a => a.id), ['holding']);
  assert.deepEqual(matchActions(actions, 'portfolio').map(a => a.id), ['holding']);
  assert.deepEqual(matchActions(actions, 'add theme'), []);
  assert.equal(normalizeSearch('Café'), 'cafe');
});

test('an empty term keeps every action in order', () => {
  assert.deepEqual(matchActions(actions, '  ').map(a => a.id), ['holding', 'theme', 'rule']);
});
