import test from 'node:test';
import assert from 'node:assert/strict';
import { parseLimit, readLimit, writeLimit, concentrationWarnings, CONCENTRATION_KEY } from '../src/concentrationLogic.ts';

test('only sensible limits are accepted', () => {
  assert.equal(parseLimit('25'), 25);
  assert.equal(parseLimit(' 12.5 '), 12.5);
  for (const bad of ['', '  ', null, undefined, '4', '101', 'abc', 'NaN', '-3']) assert.equal(parseLimit(bad), null, String(bad));
});

test('the limit is remembered and cleared', () => {
  const data = {};
  const store = { getItem: k => data[k] ?? null, setItem: (k, v) => { data[k] = v; }, removeItem: k => { delete data[k]; } };
  writeLimit(store, 30);
  assert.equal(data[CONCENTRATION_KEY], '30');
  assert.equal(readLimit(store), 30);
  writeLimit(store, null);
  assert.equal(readLimit(store), null);
  assert.equal(readLimit({ getItem: () => { throw new Error('blocked'); } }), null);
});

test('warnings list only weights above the limit, largest first, and say nothing without a limit', () => {
  const positions = [{ name: 'MU', weight: 22 }, { name: 'NVDA', weight: 41.26 }, { name: 'AVGO', weight: 30 }];
  const groups = [{ name: 'Compute', weight: 88 }];
  const out = concentrationWarnings(30, positions, groups);
  assert.deepEqual(out.positions, ['NVDA is 41.3% of priced holdings, above your 30% limit.']);
  assert.deepEqual(out.groups, ['Compute is 88.0% of priced holdings, above your 30% limit.']);
  assert.deepEqual(concentrationWarnings(null, positions, groups), { positions: [], groups: [] });
  assert.deepEqual(concentrationWarnings(95, positions, groups), { positions: [], groups: [] });
});

test('a weight that rounds to the limit is not reported as above it', () => {
  const rows = [{ name: 'AAA', weight: 30.04 }, { name: 'BBB', weight: 30.06 }];
  assert.deepEqual(concentrationWarnings(30, rows, []).positions, ['BBB is 30.1% of priced holdings, above your 30% limit.']);
});
