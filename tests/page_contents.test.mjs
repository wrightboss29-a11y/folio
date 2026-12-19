import test from 'node:test';
import assert from 'node:assert/strict';
import { filterHeadings, headingLabel, sameHeadings, shouldShow, slugify, summaryLabel, uniqueId } from '../src/pageContentsLogic.ts';

test('headingLabel collapses whitespace', () => {
  assert.equal(headingLabel('  Price\n  ranges  '), 'Price ranges');
  assert.equal(headingLabel(null), '');
});

test('slugify is id-safe and never empty', () => {
  assert.equal(slugify('52-week Ranges & Moves!'), '52-week-ranges-moves');
  assert.equal(slugify('Café résumé'), 'cafe-resume');
  assert.equal(slugify('   '), 'section');
  assert.equal(slugify('★★'), 'section');
  assert.ok(slugify('x'.repeat(200)).length <= 48);
  assert.match(slugify('a '.repeat(30)), /^[a-z0-9-]*[a-z0-9]$/);
});

test('uniqueId avoids taken ids', () => {
  const taken = new Set(['pgc-holdings']);
  assert.equal(uniqueId('Holdings', taken), 'pgc-holdings-2');
  assert.equal(uniqueId('Holdings', taken), 'pgc-holdings-3');
  assert.equal(uniqueId('News', taken), 'pgc-news');
  assert.ok(taken.has('pgc-news'));
});

test('filterHeadings drops empty entries, keeps order', () => {
  const out = filterHeadings([{ id: 'a', text: 'A' }, { id: 'b', text: '' }, { id: 'c', text: 'C' }]);
  assert.deepEqual(out.map(h => h.id), ['a', 'c']);
});

test('shown only with 4 or more headings', () => {
  const h = n => Array.from({ length: n }, (_, i) => ({ id: `h${i}`, text: `H${i}` }));
  assert.equal(shouldShow(h(3)), false);
  assert.equal(shouldShow(h(4)), true);
});

test('summaryLabel and sameHeadings', () => {
  assert.equal(summaryLabel(7), 'On this page (7)');
  assert.ok(sameHeadings([{ id: 'a', text: 'A' }], [{ id: 'a', text: 'A' }]));
  assert.ok(!sameHeadings([{ id: 'a', text: 'A' }], [{ id: 'a', text: 'B' }]));
});
