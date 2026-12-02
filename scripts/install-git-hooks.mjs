#!/usr/bin/env node
// Installs local pre-commit and pre-push hooks that run the quick checks.
//   node scripts/install-git-hooks.mjs [--uninstall] [--target REPO_DIR]
// pre-commit: scripts/check-line-endings.mjs --staged  (fast)
// pre-push:   verify-folio --changed --quick           (tests + type check for what changed)
// Skip once with `git commit --no-verify` / `git push --no-verify`. Hooks are per clone (not
// committed). An existing hook that this script did not write is never overwritten.
import { spawnSync } from 'node:child_process';
import { chmodSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, isAbsolute, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const MARK = '# folio-hook: installed by scripts/install-git-hooks.mjs';
const HOOKS = {
  'pre-commit': 'node scripts/check-line-endings.mjs --staged',
  'pre-push': 'node .claude/skills/verify-folio/scripts/verify.mjs --changed --quick',
};

export const hookScript = command => `#!/bin/sh\n${MARK}\ncd "$(git rev-parse --show-toplevel)" || exit 1\n${command}\n`;

export function install(hooksDir, { uninstall = false } = {}) {
  const report = [];
  for (const [name, command] of Object.entries(HOOKS)) {
    const file = join(hooksDir, name);
    const ours = existsSync(file) && readFileSync(file, 'utf8').includes(MARK);
    if (existsSync(file) && !ours) { report.push({ name, status: 'kept-existing' }); continue; }
    if (uninstall) { if (ours) rmSync(file); report.push({ name, status: ours ? 'removed' : 'absent' }); continue; }
    mkdirSync(hooksDir, { recursive: true });
    writeFileSync(file, hookScript(command));
    chmodSync(file, 0o755);
    report.push({ name, status: ours ? 'updated' : 'installed' });
  }
  return report;
}

function main() {
  const argv = process.argv.slice(2);
  const target = resolve(argv.includes('--target') ? argv[argv.indexOf('--target') + 1] : join(dirname(fileURLToPath(import.meta.url)), '..'));
  const r = spawnSync('git', ['rev-parse', '--git-path', 'hooks'], { cwd: target, encoding: 'utf8' });
  if (r.status !== 0) { console.error(`${target} is not a repository.`); process.exit(1); }
  const dir = r.stdout.trim();
  const report = install(isAbsolute(dir) ? dir : join(target, dir), { uninstall: argv.includes('--uninstall') });
  for (const { name, status } of report) console.log(`${name}: ${status}`);
  if (report.some(x => x.status === 'kept-existing')) { console.error('An existing hook was left alone; merge the Folio command into it by hand.'); process.exit(1); }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) main();
