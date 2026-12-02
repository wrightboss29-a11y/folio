import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import folioDarkTheme, { mapValue, darkSelector, parseColor, relativeLuminance, roleFor, parseCompounds, selectorCovers } from '../scripts/dark-theme.mjs';

// postcss ships inside vite; resolve it from there so no dependency is added.
const postcss = createRequire(createRequire(import.meta.url).resolve('vite'))('postcss');
const generate = async css => (await postcss([folioDarkTheme()]).process(css, { from: '/app/src/test.css' })).root;
const twins = root => { const out = []; root.walkRules(r => { if (r.parent.type === 'root' && r.selector.includes('data-theme')) out.push(r); }); return out; };
const twinOf = (root, selector) => twins(root).filter(r => r.selector.replace(/\s+/g, ' ') === `html[data-theme="dark"] ${selector}`);
const decl = (rule, prop) => rule.nodes.find(d => d.prop === prop)?.value;

const lum = value => relativeLuminance(parseColor(value).rgb);
const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

test('light surfaces become dark and dark ink becomes readable light text', () => {
  const panel = mapValue('#fff', 'bg'), page = mapValue('#f6f7f3', 'bg');
  assert.ok(lum(panel) < 0.05 && lum(page) < 0.05, 'surfaces are dark');
  assert.ok(lum(panel) > lum(page), 'white panels sit slightly above the page');
  for (const ink of ['#26342c', '#7d877d', '#a0a991', '#c4ccba'])
    assert.ok(contrast(mapValue(ink, 'fg'), panel) >= 4.5, `${ink} is readable on a dark panel`);
});

test('already-dark backgrounds, light text, alpha and transparency are preserved', () => {
  assert.equal(mapValue('#1f3b2d', 'bg'), '#1f3b2d');
  assert.equal(mapValue('#edf3df', 'fg'), '#edf3df');
  assert.match(mapValue('rgba(255,255,255,.65)', 'bg'), /^rgba\(\d+,\d+,\d+,0\.65\)$/);
  assert.equal(mapValue('#ffffff00', 'bg'), '#ffffff00');
  assert.equal(mapValue('0 2px 3px #1837210c', 'shadow'), '0 2px 3px #1837210c');
});

test('dark twins are scoped to the dark theme and keep every selector', () => {
  assert.equal(darkSelector(':root'), 'html[data-theme="dark"]');
  assert.equal(darkSelector('html body'), 'html[data-theme="dark"] body');
  assert.equal(darkSelector('.a, .b :is(.c,.d)'), 'html[data-theme="dark"] .a,\nhtml[data-theme="dark"] .b :is(.c,.d)');
  assert.equal(roleFor('border-top'), 'border');
  assert.equal(roleFor('--muted'), 'fg');
  assert.equal(roleFor('width'), null);
});

test('selectors parse into compounds and cover each other per state and ancestor', () => {
  assert.deepEqual(parseCompounds('.a>.b:not(.x y) + c.d::before').map(c => [c.comb, ...c.tokens]),
    [['', '.a'], ['>', '.b', ':not(.x y)'], ['+', 'c', '.d', '::before']]);
  const covers = (s, i) => selectorCovers(parseCompounds(s), parseCompounds(i));
  const island = '.calendar-day.today .calendar-day-number';
  assert.ok(covers(island, island));
  assert.ok(covers('.grid .calendar-day.today .calendar-day-number:hover', island), 'more specific and stateful still inside');
  assert.ok(covers('.calendar-day.today .calendar-day-number span', island), 'descendants are inside');
  assert.ok(!covers('.calendar-day-number', island), 'plain class is not the island');
  assert.ok(!covers('.calendar-day.outside-month .calendar-day-number', island), 'other modifier is not the island');
  assert.ok(!covers('.tab', '.tab:hover'), 'a state island does not cover the plain element');
  assert.ok(!covers('.a .b', '.a > .b'), 'child combinator is stricter than descendant');
  assert.ok(covers('.a > .b', '.a .b'));
});

test('a dark variant of a class no longer removes the dark twin of the ordinary class', async () => {
  const root = await generate(`
    .day-number { color: #4b594d; }
    .day.today .day-number { background: #2f6445; color: white; }
    .day.outside .day-number { color: #6a7068; }
    .tab { color: #26342c; }
    .tab:hover { background: #2f6445; color: #fff; }`);
  assert.equal(twinOf(root, '.day-number').length, 1, 'ordinary number is themed');
  assert.ok(lum(decl(twinOf(root, '.day-number')[0], 'color')) > 0.3, 'and becomes light');
  assert.equal(twinOf(root, '.day.outside .day-number').length, 1);
  const today = twinOf(root, '.day.today .day-number');
  assert.equal(decl(today[0], 'background'), '#2f6445', 'the island keeps its own colors');
  assert.equal(twinOf(root, '.tab').length, 1, 'base of a hover-only island is themed');
  assert.equal(decl(twinOf(root, '.tab:hover')[0], 'background'), '#2f6445');
});

test('island rules are restated under the dark scope so they beat twins of less specific rules', async () => {
  const root = await generate(`
    .banner-meta { color: #93a88b; }
    .banner { background: #213e2e; }
    .banner .banner-meta { color: #c5d2b8; }
    .banner .card-front { background: #f7f8ef; }
    .banner .card-front strong { color: #4e6742; }`);
  assert.equal(decl(twinOf(root, '.banner .banner-meta')[0], 'color'), '#c5d2b8');
  const rank = sel => sel.split(/[.\[]/).length;
  assert.ok(rank(twinOf(root, '.banner .banner-meta')[0].selector) > rank(twinOf(root, '.banner-meta')[0].selector));
  const strong = twinOf(root, '.banner .card-front strong')[0];
  assert.ok(lum(decl(strong, 'color')) > 0.3, 'a light card inside a dark island is themed again');
});

test('twins stay inside their at-rules and islands are scoped to their media query', async () => {
  const root = await generate(`
    .x { background: #fff; color: #26342c; }
    @media (max-width: 760px) { .x { background: #213e2e; color: #fff; } .x span { color: #ddd; } }
    @supports (display: grid) { .y { color: #26342c; } }`);
  assert.equal(twinOf(root, '.x').length, 1, 'base .x is themed, only the media variant is an island');
  const mediaTwins = []; root.walkAtRules('media', a => a.walkRules(r => mediaTwins.push(r.selector)));
  assert.ok(mediaTwins.some(s => s.includes('data-theme') && s.endsWith('.x')), 'island pinned inside the media query');
  let inSupports = 0; root.walkAtRules('supports', a => a.walkRules(r => { if (r.selector.includes('data-theme')) inSupports++; }));
  assert.equal(inSupports, 1);
});
