import test from 'node:test';
import assert from 'node:assert/strict';
import { streaksView, streakText } from '../src/priceStreaksLogic.ts';

const s = (symbol, length, from_close, to_close, pct, name = `${symbol} Inc`) => ({ symbol, name, length, from_close, to_close, pct });

test('missing or garbage data hides the panel', () => {
  for (const bad of [undefined, null, 'x', 5, {}, { up: [] }, { up: 'no', down: [] }]) assert.equal(streaksView(bad), null);
});
test('neutral wording, singular and plural', () => {
  assert.equal(streakText('up', 4), 'closed higher 4 sessions in a row');
  assert.equal(streakText('down', 3), 'closed lower 3 sessions in a row');
  assert.equal(streakText('up', 1), 'closed higher 1 session in a row');
});
test('rows keep server order; the as-of market date is not moved by a time zone', () => {
  const v = streaksView({ as_of: '2026-03-09', up: [s('AAA', 4, 9, 13, 44.444), s('BBB', 2, 10, 9.5, -5)], down: [s('CCC', 3, 11, 8, -27.27)] });
  assert.equal(v.asOf, 'Mar 9, 2026');
  assert.deepEqual(v.up.map(r => [r.symbol, r.text, r.move]), [
    ['AAA', 'closed higher 4 sessions in a row', '9.00 to 13.00 (+44.4%)'],
    ['BBB', 'closed higher 2 sessions in a row', '10.00 to 9.50 (-5.0%)']]);
  assert.deepEqual(v.down.map(r => [r.symbol, r.text]), [['CCC', 'closed lower 3 sessions in a row']]);
});
test('malformed rows and streaks under 2 are dropped; no data stays empty, never invented', () => {
  const v = streaksView({ as_of: null, up: [null, s('', 3, 1, 2, 1), s('X', 1, 1, 2, 1), s('Y', 3, 'a', 2, 1), s('Z', 3, 1, 2, NaN), s('OK', 2, 1, 2, 100)], down: [] });
  assert.equal(v.asOf, null);
  assert.deepEqual(v.up.map(r => r.symbol), ['OK']);
  assert.deepEqual(v.down, []);
});
