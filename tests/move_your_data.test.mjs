import test from 'node:test';
import assert from 'node:assert/strict';
import { parseExportFile, summariseResult, fileImportBody, validDatabasePath, exportFileName } from '../src/moveYourDataLogic.ts';

test('parseExportFile validates size and JSON', () => {
  assert.equal(parseExportFile(10, 'nope').ok, false);
  assert.equal(parseExportFile(10, '[]').ok, false);
  assert.equal(parseExportFile(30e6, '{}').ok, false);
  assert.equal(parseExportFile(2, '{}').ok, true);
});
test('summariseResult words a preview and skipped items', () => {
  const l = summariseResult({ dry_run: true, applied: { instruments: 3, positions: 0, rules: 1 }, skipped: [{ reason: 'x' }], warnings: [] });
  assert.match(l[0], /nothing has been changed/);
  assert.match(l[1], /3 tickers, 1 rules/);
  assert.match(l[2], /1 item was skipped/);
});
test('request bodies and helpers', () => {
  assert.deepEqual(fileImportBody({ a: 1 }, true, false), { export: { a: 1 }, dry_run: true, overwrite_positions: false });
  assert.equal(validDatabasePath('  '), false);
  assert.match(exportFileName(new Date('2026-01-02T00:00:00Z')), /2026-01-02\.json$/);
});
