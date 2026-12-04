import test from 'node:test';
import assert from 'node:assert/strict';
import { archiveCandidates, gapCauses, historyChart, historyCsv, pathOf } from '../src/roundFiveLogic.ts';

test('value history: a null value breaks the line, never joined or filled', () => {
  const c = historyChart({ points: [
    { date: '2026-11-02', value: 100 }, { date: '2026-11-03', value: 110 },
    { date: '2026-11-04', value: null, missing: ['AAA'] },
    { date: '2026-11-05', value: 90 }, { date: '2026-11-06', value: null }, { date: '2026-11-09', value: 120 },
  ] }, 500, 100);
  assert.equal(c.segments.length, 3);
  assert.deepEqual(c.segments.map(s => s.map(p => p.date)), [['2026-11-02', '2026-11-03'], ['2026-11-05'], ['2026-11-09']]);
  assert.equal(c.segments[0][1].x, 100);
  assert.equal(c.segments[2][0].y, 0);
  assert.equal(c.segments[1][0].y, 100);
  assert.equal(c.gaps, 2);
  assert.equal(c.tone, 'up');
  assert.match(c.summary, /From \$100\.00 on 2026-11-02 to \$120\.00 on 2026-11-09: \+\$20\.00 \(\+20\.00%\)\. 2 dates/);
  assert.equal(pathOf(c.segments[0]), 'M0.0,66.7L100.0,33.3');
});

test('value history: empty and all-gap states stay empty', () => {
  assert.equal(historyChart(null, 10, 10), null);
  assert.equal(historyChart({}, 10, 10), null);
  assert.deepEqual(historyChart({ points: [] }, 10, 10).segments, []);
  const allGaps = historyChart({ points: [{ date: '2026-11-02', value: null }] }, 10, 10);
  assert.equal(allGaps.summary, null);
  assert.equal(allGaps.gaps, 1);
});

test('archive candidates skip archived and held tickers', () => {
  const v = archiveCandidates([
    { symbol: 'ZZZ', name: 'Z', status: 'watching', position: null },
    { symbol: 'AAA', name: 'A', status: 'unverified', position: { quantity: 0 } },
    { symbol: 'HLD', name: 'H', status: 'watching', position: { quantity: 3 } },
    { symbol: 'OLD', name: 'O', status: 'archived', position: null },
  ]);
  assert.deepEqual(v.map(i => i.symbol), ['AAA', 'ZZZ']);
  assert.deepEqual(archiveCandidates(null), []);
});

test('value history: gap causes are counted per holding and the CSV keeps gaps empty', () => {
  const data = { points: [
    { date: '2026-11-02', value: 100 },
    { date: '2026-11-03', value: null, missing: ['BBB', 'AAA'] },
    { date: '2026-11-04', value: null, missing: ['AAA'] },
  ] };
  assert.deepEqual(gapCauses(data), [{ symbol: 'AAA', dates: 2 }, { symbol: 'BBB', dates: 1 }]);
  assert.deepEqual(gapCauses({ points: [{ date: '2026-11-02', value: 1 }] }), []);
  assert.deepEqual(gapCauses(null), []);
  assert.equal(historyCsv(data), 'Date,Portfolio value,Holdings without a close\r\n2026-11-02,100,\r\n2026-11-03,,BBB;AAA\r\n2026-11-04,,AAA\r\n');
});
