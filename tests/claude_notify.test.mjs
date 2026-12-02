import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

// The Windows toast text is placed inside a PowerShell single-quoted string, and alert text comes from
// news and filings. Pull the escaping function out of the shell script and test it directly.
const source = readFileSync(new URL('../claude-desktop/folio-claude.js', import.meta.url), 'utf8');
const match = source.match(/const x = \(v\) => (v\.replace\([^\n]+\));/);
assert.ok(match, 'toast escaping function not found');
const escape = new Function('v', `return ${match[1]};`);

test('toast text keeps only letters, digits, spaces and numeric entities', () => {
  const hostile = ["Apple\u2019s results", "Foo\u2019; Start-Process calc; \u2018", "a\u201Ab\u201Bc", "$(calc) `x` &#39; <b>", "tab\tnew\nline", "emoji \u{1F600}"];
  for (const text of hostile) assert.match(escape(text), /^(?:[A-Za-z0-9 ]|&#\d+;)*$/, text);
});

test('curly apostrophes cannot end a PowerShell string and the text is recoverable', () => {
  assert.equal(escape('Apple\u2019s'), 'Apple&#8217;s');
  assert.equal(escape("it's"), 'it&#39;s');
  assert.ok(!/['\u2018\u2019\u201A\u201B]/u.test(escape("x\u2019; y\u2018 z'")));
  assert.equal(escape('\u{1F600}'), '&#128512;');
});
