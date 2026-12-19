#!/usr/bin/env node
// Line-ending guard (AGENTS.md: keep each file's existing line endings).
//   node scripts/check-line-endings.mjs            files pinned in .gitattributes must be LF in the index
//   node scripts/check-line-endings.mjs --staged   also flag staged files whose style flipped CRLF<->LF vs HEAD
// Exit code 1 when a problem is found. Used by the git hooks from scripts/install-git-hooks.mjs.
import { spawnSync } from 'node:child_process';

const git = (...args) => spawnSync('git', args, { encoding: 'buffer', maxBuffer: 256 * 1024 * 1024 });
const text = r => r.stdout.toString('utf8');
const style = buf => {
  const s = buf.toString('latin1');
  const crlf = (s.match(/\r\n/g) || []).length, lf = (s.match(/\n/g) || []).length - crlf;
  return crlf && !lf ? 'CRLF' : lf && !crlf ? 'LF' : crlf && lf ? 'mixed' : 'none';
};

export function pinnedProblems(eolListing) {
  // "i/mixed w/lf attr/text eol=crlf\tpath": a pinned file is stored as LF and converted on checkout.
  return eolListing.split('\n').flatMap(line => {
    const m = line.match(/^i\/(\S+)\s+w\/\S+\s+attr\/(.*?)\s*\t(.+)$/);
    return m && /eol=(lf|crlf)/.test(m[2]) && m[1] !== 'lf' && m[1] !== 'none'
      ? [`${m[3]}: stored with ${m[1]} line endings but .gitattributes pins it (${m[2].trim()}); store it as LF (git add --renormalize ${m[3]})`] : [];
  });
}

function main() {
  if (git('rev-parse', '--show-toplevel').status !== 0) { console.error('Not inside a git repository.'); process.exit(1); }
  const problems = pinnedProblems(text(git('ls-files', '--eol')));
  if (process.argv.includes('--staged')) {
    for (const file of text(git('diff', '--cached', '--name-only', '--diff-filter=M', '-z')).split('\0').filter(Boolean)) {
      const before = git('show', `HEAD:${file}`), after = git('show', `:${file}`);
      if (before.status || after.status) continue;
      const [a, b] = [style(before.stdout), style(after.stdout)];
      if ((a === 'CRLF' || a === 'LF') && b !== a && b !== 'none') problems.push(`${file}: line endings changed from ${a} to ${b}; restore ${a} so the diff shows only real changes`);
    }
  }
  if (problems.length) { console.error('Line-ending problems:\n  ' + problems.join('\n  ')); process.exit(1); }
  console.log('Line endings OK.');
}

import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';
if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) main();
