import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const css = readFileSync(new URL('../src/mobile-touch.css', import.meta.url), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
const sizes = [...css.matchAll(/font-size:\s*([\d.]+)px/g)].map(m => Number(m[1]));
const calendar = readFileSync(new URL('../src/EventsCalendar.tsx', import.meta.url), 'utf8');

test('mobile-touch.css sits entirely inside the phone media query', () => {
  assert.match(css.trim(), /^@media \(max-width:760px\)\{[\s\S]*\}$/);
  assert.equal((css.match(/@media/g) || []).length, 1);
});

test('mobile-touch.css only uses 0 (calendar markers), 11px text and 16px inputs', () => {
  assert.ok(sizes.length >= 4);
  for (const size of sizes) assert.ok([0, 11, 16].includes(size), `unexpected font-size ${size}px`);
});

test('the whole calendar day cell selects the day, buttons inside keep their own handlers', () => {
  assert.match(calendar, /role="gridcell"[^>]*onClick=\{event => \{ if \(\(event\.target as HTMLElement\)\.closest\('button'\)\) return; setSelectedDay\(key\)/);
});
