#!/usr/bin/env node
// Fails when two tracked source files differ only by letter case or by .ts/.tsx extension.
// Linux resolves them as different modules; macOS and Windows file systems (and TypeScript's
// extension-less imports) do not, so the build breaks only on a user's machine.
import { execFileSync } from 'node:child_process';

const files = execFileSync('git', ['ls-files', 'src'], { encoding: 'utf8' }).split('\n').filter(Boolean);
const groups = new Map();
for (const file of files) {
  if (!/\.(tsx?|jsx?)$/.test(file)) continue;
  const key = file.replace(/\.(tsx?|jsx?)$/, '').toLowerCase();
  groups.set(key, [...(groups.get(key) ?? []), file]);
}
const clashes = [...groups.values()].filter(list => list.length > 1);
if (clashes.length) {
  console.error('Source files that collide on case-insensitive file systems:');
  for (const list of clashes) console.error('  ' + list.join('  <->  '));
  process.exit(1);
}
console.log(`No case-insensitive module collisions in ${files.length} tracked src files.`);
