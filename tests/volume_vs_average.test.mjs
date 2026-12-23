import test from 'node:test';
import assert from 'node:assert/strict';
import { rankVolumeRatios, formatVolumeRatio } from '../src/volumeVsAverageLogic.ts';

const inst = (symbol, ratio) => ({ symbol, name: `${symbol} Co`, daily_indicators: ratio === undefined ? undefined : { volume_ratio: ratio } });
const symbols = rows => rows.map(row => row.symbol);

test('highest first, missing last, ties by symbol', () => {
  const list = [inst('B', 1.2), inst('NUL', null), inst('A', 1.2), inst('HI', 2.4), inst('NONE', undefined), inst('Z', 0)];
  assert.deepEqual(symbols(rankVolumeRatios(list)), ['HI', 'A', 'B', 'Z', 'NONE', 'NUL']);
});

test('lowest first keeps missing last', () => {
  const list = [inst('B', 1.2), inst('NUL', null), inst('A', 1.2), inst('HI', 2.4), inst('Z', 0)];
  assert.deepEqual(symbols(rankVolumeRatios(list, true)), ['Z', 'A', 'B', 'HI', 'NUL']);
});

test('non-finite and non-number ratios are treated as missing', () => {
  const rows = rankVolumeRatios([inst('N', NaN), inst('I', Infinity), inst('S', '1.5'), inst('OK', 1)]);
  assert.deepEqual(rows.map(row => row.ratio), [1, null, null, null]);
});

test('empty list and input not mutated', () => {
  assert.deepEqual(rankVolumeRatios([]), []);
  const list = [inst('B', 1), inst('A', 2)];
  rankVolumeRatios(list);
  assert.deepEqual(symbols(list), ['B', 'A']);
});

test('formatting', () => {
  assert.equal(formatVolumeRatio(1.84), '1.8×');
  assert.equal(formatVolumeRatio(0), '0.0×');
  assert.equal(formatVolumeRatio(null), '—');
});
