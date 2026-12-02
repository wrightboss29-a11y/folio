import test from 'node:test';
import assert from 'node:assert/strict';
import { mapValue, darkSelector, parseColor, relativeLuminance, roleFor } from '../scripts/dark-theme.mjs';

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
