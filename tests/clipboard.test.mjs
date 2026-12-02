import test from 'node:test';
import assert from 'node:assert/strict';
import { copyText, tableToTsv } from '../src/clipboard.ts';

test('tableToTsv keeps one row per line and flattens whitespace inside cells', () => {
  assert.equal(tableToTsv([['Company', 'Return'], ['NVDA\n NVIDIA', '+1.20%'], ['X\ty', '—']]), 'Company\tReturn\nNVDA NVIDIA\t+1.20%\nX y\t—');
  assert.equal(tableToTsv([]), '');
});

test('copyText reports success and failure honestly', async () => {
  let written = '';
  assert.equal(await copyText('abc', { writeText: async value => { written = value; } }), true);
  assert.equal(written, 'abc');
  // No document in Node, so a rejecting clipboard has no fallback and must report failure.
  assert.equal(await copyText('abc', { writeText: async () => { throw new Error('denied'); } }), false);
  assert.equal(await copyText('abc', undefined), false);
});
