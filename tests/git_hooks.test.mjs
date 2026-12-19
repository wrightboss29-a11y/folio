import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { hookScript, install } from '../scripts/install-git-hooks.mjs';

const REPO = join(dirname(fileURLToPath(import.meta.url)), '..');
const dirs = [];
process.on('exit', () => dirs.forEach(d => rmSync(d, { recursive: true, force: true })));
const temp = () => { const d = mkdtempSync(join(tmpdir(), 'folio-hooks-')); dirs.push(d); return d; };
const env = () => { const e = { ...process.env }; for (const k of ['GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_PREFIX']) delete e[k]; return e; };
const GIT = !spawnSync('git', ['--version']).error;

test('install writes executable pre-commit and pre-push hooks, is repeatable and uninstalls cleanly', () => {
  const hooks = join(temp(), 'hooks');
  assert.deepEqual(install(hooks).map(r => r.status), ['installed', 'installed']);
  assert.match(readFileSync(join(hooks, 'pre-commit'), 'utf8'), /check-line-endings\.mjs --staged/);
  assert.match(readFileSync(join(hooks, 'pre-push'), 'utf8'), /verify\.mjs --changed --quick/);
  if (process.platform !== 'win32') assert.ok(statSync(join(hooks, 'pre-push')).mode & 0o100, 'executable');
  assert.deepEqual(install(hooks).map(r => r.status), ['updated', 'updated']);
  assert.deepEqual(install(hooks, { uninstall: true }).map(r => r.status), ['removed', 'removed']);
  assert.ok(!existsSync(join(hooks, 'pre-commit')));
});

test('a hook the user wrote is never overwritten or removed', () => {
  const hooks = temp();
  writeFileSync(join(hooks, 'pre-commit'), '#!/bin/sh\necho mine\n');
  assert.deepEqual(install(hooks).map(r => r.status), ['kept-existing', 'installed']);
  assert.equal(readFileSync(join(hooks, 'pre-commit'), 'utf8'), '#!/bin/sh\necho mine\n');
  install(hooks, { uninstall: true });
  assert.ok(existsSync(join(hooks, 'pre-commit')));
  assert.match(hookScript('x'), /^#!\/bin\/sh\n# folio-hook/);
});

test('end to end: the installed pre-commit hook rejects a whole-file CRLF to LF rewrite', { skip: !GIT && 'git not available' }, () => {
  const repo = temp();
  const git = (...a) => spawnSync('git', ['-c', 'user.name=T', '-c', 'user.email=t@example.com', '-c', 'core.autocrlf=false', ...a], { cwd: repo, env: env(), encoding: 'utf8' });
  git('init', '-q');
  mkdirSync(join(repo, 'scripts'));
  copyFileSync(join(REPO, 'scripts', 'check-line-endings.mjs'), join(repo, 'scripts', 'check-line-endings.mjs'));
  writeFileSync(join(repo, 'a.txt'), 'one\r\ntwo\r\n');
  git('add', '-A'); assert.equal(git('commit', '-q', '-m', 'init').status, 0);
  const done = spawnSync(process.execPath, [join(REPO, 'scripts', 'install-git-hooks.mjs'), '--target', repo], { encoding: 'utf8', env: env() });
  assert.equal(done.status, 0, done.stderr);
  if (process.platform === 'win32') return; // the sh hook needs Git for Windows' shell; covered on Linux/macOS
  writeFileSync(join(repo, 'a.txt'), 'one\ntwo\n');
  git('add', 'a.txt');
  const bad = git('commit', '-q', '-m', 'rewrite');
  assert.notEqual(bad.status, 0);
  assert.match(bad.stderr, /line endings changed from CRLF to LF/);
  writeFileSync(join(repo, 'a.txt'), 'one\r\ntwo\r\nthree\r\n');
  git('add', 'a.txt');
  assert.equal(git('commit', '-q', '-m', 'real change').status, 0);
});
