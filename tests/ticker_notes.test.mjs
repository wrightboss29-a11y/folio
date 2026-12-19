import test from 'node:test';
import assert from 'node:assert/strict';
import { readNotes, writeNote, MAX_NOTE_LENGTH } from '../src/tickerNotesLogic.ts';

const memory = (initial = {}) => { const data = { ...initial }; return { getItem: k => data[k] ?? null, setItem: (k, v) => { data[k] = v; }, data }; };

test('a note round-trips and an empty note removes it', () => {
  const store = memory();
  assert.equal(writeNote(store, 'NVDA', 'Check supply chain', new Date('2026-01-02T03:04:05Z')), true);
  assert.deepEqual(readNotes(store), { NVDA: { text: 'Check supply chain', updated: '2026-01-02T03:04:05.000Z' } });
  assert.equal(writeNote(store, 'NVDA', '   '), true);
  assert.deepEqual(readNotes(store), {});
});

test('bad symbols, long text and corrupt storage are handled', () => {
  const store = memory();
  assert.equal(writeNote(store, 'bad symbol!', 'x'), false);
  writeNote(store, 'MU', 'a'.repeat(MAX_NOTE_LENGTH + 50));
  assert.equal(readNotes(store).MU.text.length, MAX_NOTE_LENGTH);
  assert.deepEqual(readNotes(memory({ 'folio-ticker-notes-v1': '[1,2]' })), {});
  assert.deepEqual(readNotes(memory({ 'folio-ticker-notes-v1': 'not json' })), {});
  assert.deepEqual(readNotes(undefined), {});
});

test('a storage that throws reports failure instead of crashing', () => {
  const store = { getItem: () => null, setItem: () => { throw new Error('quota'); } };
  assert.equal(writeNote(store, 'AVGO', 'note'), false);
});
