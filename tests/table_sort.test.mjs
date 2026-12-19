import test from 'node:test';
import assert from 'node:assert/strict';
import { ariaSortFor, nextSort, sortRows } from '../src/tableSort.ts';

const rows = [{ s: 'B', v: 2 }, { s: 'A', v: null }, { s: 'C', v: 10 }, { s: 'D', v: 2 }, { s: 'E', v: NaN }];
const pick = (row, key) => row[key];

test('missing values stay last in both directions and ties keep their order', () => {
  assert.deepEqual(sortRows(rows, { key: 'v', direction: 'desc' }, pick).map(r => r.s), ['C', 'B', 'D', 'A', 'E']);
  assert.deepEqual(sortRows(rows, { key: 'v', direction: 'asc' }, pick).map(r => r.s), ['B', 'D', 'C', 'A', 'E']);
});

test('strings sort naturally and null sort keeps the original order', () => {
  assert.deepEqual(sortRows([{ s: 'T10' }, { s: 'T2' }], { key: 's', direction: 'asc' }, pick).map(r => r.s), ['T2', 'T10']);
  assert.deepEqual(sortRows(rows, null, pick), rows);
});

test('header click cycles first direction, opposite, then default', () => {
  let s = nextSort(null, 'v');
  assert.deepEqual(s, { key: 'v', direction: 'desc' });
  s = nextSort(s, 'v');
  assert.deepEqual(s, { key: 'v', direction: 'asc' });
  assert.equal(nextSort(s, 'v'), null);
  assert.deepEqual(nextSort(s, 's', 'asc'), { key: 's', direction: 'asc' });
});

test('aria-sort reflects only the active column', () => {
  const s = { key: 'v', direction: 'asc' };
  assert.equal(ariaSortFor(s, 'v'), 'ascending');
  assert.equal(ariaSortFor(s, 's'), 'none');
  assert.equal(ariaSortFor(null, 'v'), 'none');
});
