import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

// Tests for the Claude Code hooks in .claude/hooks (wired up in .claude/settings.json).
// Exit code 2 means "block / report to Claude", 0 means "allow".
const REPO = join(dirname(fileURLToPath(import.meta.url)), '..');
const PROTECT = join(REPO, '.claude', 'hooks', 'protect-data.mjs');
const EDIT_CHECK = join(REPO, '.claude', 'hooks', 'edit-check.mjs');
// A git hook that runs these tests sets GIT_DIR; the temporary repositories must not inherit it.
const cleanEnv = () => { const env = { ...process.env }; for (const k of ['GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_PREFIX']) delete env[k]; return env; };
const hook = (script, input, cwd) =>
  spawnSync(process.execPath, [script], { input: typeof input === 'string' ? input : JSON.stringify(input), encoding: 'utf8', env: cleanEnv(), cwd });
const protect = input => hook(PROTECT, input);
const has = (cmd, args = ['--version']) => { const r = spawnSync(cmd, args, { encoding: 'utf8' }); return !r.error && r.status === 0; };
const PYTHON = ['python3', 'python'].find(c => has(c));
const GIT = has('git');
const dirs = [];
process.on('exit', () => dirs.forEach(d => rmSync(d, { recursive: true, force: true })));

// ---------------------------------------------------------------- protect-data.mjs

const FILE_TOOLS = ['Edit', 'Write', 'MultiEdit', 'NotebookEdit'];
const fileCall = (tool, path) => ({ tool_name: tool, tool_input: tool === 'NotebookEdit' ? { notebook_path: path } : { file_path: path } });

test('protect-data blocks edits to runtime data, databases and secrets with every file tool', () => {
  const blocked = [
    '/home/w/folio/data/folio.sqlite3', '/home/w/folio/data/notes.json', 'C:\\Folio\\data\\folio.sqlite3',
    '/srv/folio.db', '/srv/folio.sqlite3-wal', '/srv/folio.sqlite3-shm', '/srv/x.sqlite',
    '/home/w/folio/data/access-key.txt', '/home/w/.env', '/home/w/.env.local', '/home/w/.env.production',
    '/home/w/credentials.json', '/Users/w/Library/Application Support/Folio/provider-credentials.json',
    '/Users/w/Library/Application Support/Folio/vapid-private.pem',
  ];
  for (const tool of FILE_TOOLS) for (const path of blocked) {
    const r = protect(fileCall(tool, path));
    assert.equal(r.status, 2, `${tool} ${path} should be blocked`);
    assert.match(r.stderr, /Blocked by Folio data protection/);
  }
});

test('protect-data explains what it blocked and what to do instead', () => {
  const r = protect(fileCall('Write', '/home/w/folio/data/folio.sqlite3'));
  assert.match(r.stderr, /database file|runtime data folder/);
  assert.match(r.stderr, /folio\.sqlite3/);
  assert.match(r.stderr, /throwaway --data-dir/);
});

test('protect-data allows ordinary source files, .env.example and anything in a temp folder', () => {
  const allowed = [
    '/home/w/folio/backend/store.py', '/home/w/folio/src/style.css', '/home/w/folio/README.md', '/home/w/folio/.env.example',
    '/home/w/folio/tests/data_notes.md', '/home/w/folio/src/metadata/x.ts',
    join(tmpdir(), 'folio-verify-1', 'data', 'folio.sqlite3'), join(tmpdir(), 'x', '.env'), join(tmpdir(), 'x', 'provider-credentials.json'),
  ];
  for (const tool of FILE_TOOLS) for (const path of allowed) assert.equal(protect(fileCall(tool, path)).status, 0, `${tool} ${path} should be allowed`);
});

test('protect-data treats any folder named data as the runtime folder (deliberately conservative)', () => {
  assert.equal(protect(fileCall('Write', '/home/w/folio/src/data/helper.ts')).status, 2);
});

const bash = command => ({ tool_name: 'Bash', tool_input: { command } });
const pwsh = command => ({ tool_name: 'PowerShell', tool_input: { command } });

test('protect-data blocks shell commands that write, copy or delete protected files', () => {
  const blocked = [
    'rm data/folio.sqlite3', 'rm "data/folio.sqlite3"', 'rm -f folio.db', 'mv data/folio.sqlite3 /tmp/x',
    'cp backup.sqlite3 data/folio.sqlite3', 'echo KEY=1 > .env', 'echo x >> .env.local', 'sed -i s/a/b/ .env',
    'echo hi | tee data/a.txt', 'truncate -s 0 folio.sqlite3-wal',
    'python -c "open(\'data/x.json\',\'w\')"', 'node -e "require(\'fs\').writeFileSync(\'data/x.json\',\'\')"',
    'python3 -c "from pathlib import Path; Path(\'access-key.txt\').write_text(\'x\')"',
    'rm -rf data', 'rm -rf ./data/', 'rm -rf ../data', 'mv data data-old',
    'cat data/notes.txt > /tmp/out.txt',
  ];
  for (const command of blocked) {
    const r = protect(bash(command));
    assert.equal(r.status, 2, `${command} should be blocked`);
    assert.match(r.stderr, /Blocked by Folio data protection/);
  }
});

test('protect-data blocks PowerShell commands that touch protected files', () => {
  for (const command of ['Remove-Item data\\folio.sqlite3', 'rm data\\folio.sqlite3', 'Set-Content -Path .env -Value x',
    'Copy-Item x.db data\\folio.sqlite3', 'Remove-Item -Recurse -Force data', 'del data\\access-key.txt'])
    assert.equal(protect(pwsh(command)).status, 2, `${command} should be blocked`);
});

test('protect-data allows commands that only read, or that work in a temp folder', () => {
  const dataDir = join(tmpdir(), 'folio-x');
  const allowed = [
    'cat data/access-key.txt', 'ls data', 'python3 -m pytest tests -q', 'git status', 'pnpm install --frozen-lockfile',
    `python -m backend.server --data-dir ${dataDir} --no-network`, `python -m backend.server --data-dir=${dataDir}`,
    `sqlite3 ${join(dataDir, 'folio.sqlite3')} .tables`, `rm -rf ${join(dataDir, 'data')}`, `cp .env.example ${join(dataDir, 'env')}`,
    'rm -rf node_modules dist', 'rm -rf src/data-utils', 'echo data > notes.txt', 'git commit -m "move data fetch to the worker"',
    `echo hello > ${join(dataDir, 'out.txt')}`,
  ];
  for (const command of allowed) assert.equal(protect(bash(command)).status, 0, `${command} should be allowed`);
  assert.equal(protect(pwsh(`Remove-Item -Recurse ${join(dataDir, 'data')}`)).status, 0);
});

test('protect-data ignores other tools and fails open on input it cannot read', () => {
  assert.equal(protect({ tool_name: 'Read', tool_input: { file_path: '/home/w/folio/data/folio.sqlite3' } }).status, 0,
    'reads are limited by permissions.deny in settings.json, not by this hook');
  assert.equal(protect({ tool_name: 'Grep', tool_input: { pattern: 'x', path: 'data' } }).status, 0);
  assert.equal(protect('not json').status, 0);
  assert.equal(protect('').status, 0);
  assert.equal(protect({}).status, 0);
  assert.equal(protect({ tool_name: 'Write' }).status, 0);
});

// ---------------------------------------------------------------- edit-check.mjs

function repo() {
  const dir = mkdtempSync(join(tmpdir(), 'folio-hook-test-')); dirs.push(dir);
  const git = (...args) => spawnSync('git', ['-c', 'user.name=Test', '-c', 'user.email=test@example.com', '-c', 'core.autocrlf=false', ...args], { cwd: dir, env: cleanEnv(), encoding: 'utf8' });
  git('init', '-q');
  return {
    dir,
    path: name => join(dir, name),
    write: (name, text) => writeFileSync(join(dir, name), text),
    commit: () => { git('add', '-A'); const r = git('commit', '-q', '-m', 'test'); assert.equal(r.status, 0, r.stderr); },
  };
}
const check = file => hook(EDIT_CHECK, { tool_name: 'Edit', tool_input: { file_path: file } });

test('edit-check flags a whole-file line-ending change against the committed version', { skip: !GIT && 'git not available' }, () => {
  const r = repo();
  r.write('crlf.txt', 'one\r\ntwo\r\n'); r.write('lf.txt', 'one\ntwo\n'); r.write('mixed.txt', 'one\r\ntwo\n');
  r.commit();
  assert.equal(check(r.path('crlf.txt')).status, 0, 'unchanged CRLF file');
  r.write('crlf.txt', 'one\r\ntwo\r\nthree\r\n');
  assert.equal(check(r.path('crlf.txt')).status, 0, 'an added line that keeps CRLF');

  r.write('crlf.txt', 'one\ntwo\n');
  let out = check(r.path('crlf.txt'));
  assert.equal(out.status, 2);
  assert.match(out.stderr, /crlf\.txt: line endings changed from CRLF to LF/);
  assert.match(out.stderr, /Restore CRLF/);

  r.write('lf.txt', 'one\r\ntwo\r\n');
  out = check(r.path('lf.txt'));
  assert.equal(out.status, 2);
  assert.match(out.stderr, /from LF to CRLF/);

  r.write('lf.txt', 'one\ntwo\r\n');
  assert.match(check(r.path('lf.txt')).stderr, /from LF to mixed/);

  r.write('mixed.txt', 'one\ntwo\n');
  assert.equal(check(r.path('mixed.txt')).status, 0, 'a file that was already mixed is not policed');
});

test('edit-check leaves new files, missing files and files outside git alone', { skip: !GIT && 'git not available' }, () => {
  const r = repo();
  r.write('base.txt', 'x\n'); r.commit();
  r.write('fresh.txt', 'a\r\nb\r\n');
  assert.equal(check(r.path('fresh.txt')).status, 0, 'untracked file has no committed style to compare with');
  assert.equal(check(r.path('missing.txt')).status, 0);
  assert.equal(hook(EDIT_CHECK, { tool_name: 'Write', tool_input: {} }).status, 0);
  assert.equal(hook(EDIT_CHECK, '').status, 0);
  assert.equal(hook(EDIT_CHECK, 'not json').status, 0);
  const outside = mkdtempSync(join(tmpdir(), 'folio-hook-nogit-')); dirs.push(outside);
  writeFileSync(join(outside, 'a.txt'), 'a\r\n');
  assert.equal(check(join(outside, 'a.txt')).status, 0);
});

test('edit-check also reads the path from tool_response.filePath', { skip: !GIT && 'git not available' }, () => {
  const r = repo();
  r.write('a.txt', 'a\r\nb\r\n'); r.commit();
  r.write('a.txt', 'a\nb\n');
  const out = hook(EDIT_CHECK, { tool_name: 'Write', tool_response: { filePath: r.path('a.txt') } });
  assert.equal(out.status, 2);
});

test('edit-check reports Python syntax errors without leaving __pycache__ behind', { skip: !PYTHON && 'python not available' }, () => {
  const r = repo();
  r.write('good.py', 'x = 1\n');
  assert.equal(check(r.path('good.py')).status, 0);
  r.write('bad.py', 'def f(:\n    pass\n');
  const out = check(r.path('bad.py'));
  assert.equal(out.status, 2);
  assert.match(out.stderr, /Python syntax error/);
  assert.match(out.stderr, /bad\.py:1/);
  assert.ok(!readdirSync(r.dir).includes('__pycache__'), 'compile() check must not write .pyc files');
});

test('edit-check rejects invalid JSON and accepts valid JSON', () => {
  const r = repo();
  r.write('ok.json', '{"a": [1, 2]}\n');
  assert.equal(check(r.path('ok.json')).status, 0);
  r.write('bad.json', '{"a": }');
  const out = check(r.path('bad.json'));
  assert.equal(out.status, 2);
  assert.match(out.stderr, /bad\.json is not valid JSON/);
});

// ---------------------------------------------------------------- settings.json wiring

test('settings.json runs both hooks on the tools they are written for, and the files exist', () => {
  const settings = JSON.parse(readFileSync(join(REPO, '.claude', 'settings.json'), 'utf8'));
  const entry = (event, script) => (settings.hooks[event] || []).find(e => e.hooks.some(h => h.command.includes(script)));
  const pre = entry('PreToolUse', 'protect-data.mjs'), post = entry('PostToolUse', 'edit-check.mjs');
  assert.ok(pre && post, 'both hooks are registered');
  for (const tool of ['Edit', 'Write', 'MultiEdit', 'NotebookEdit', 'Bash', 'PowerShell']) assert.match(pre.matcher, new RegExp(`\\b${tool}\\b`), `${tool} is guarded`);
  for (const tool of ['Edit', 'Write', 'MultiEdit']) assert.match(post.matcher, new RegExp(`\\b${tool}\\b`));
  for (const script of [PROTECT, EDIT_CHECK]) assert.ok(existsSync(script));
  for (const deny of ['Read(./data/**)', 'Read(./**/access-key.txt)', 'Read(./.env)']) assert.ok(settings.permissions.deny.includes(deny), `${deny} stays denied`);
});

test('on-stop holds a cloud session on a failing check, skips unchanged code and gives up after three tries', { skip: process.platform === 'win32' }, () => {
  const dir = mkdtempSync(join(tmpdir(), 'folio-stop-'));
  const sh = (cmd) => spawnSync('bash', ['-c', cmd], { cwd: dir, encoding: 'utf8' });
  mkdirSync(join(dir, 'scripts'));
  writeFileSync(join(dir, 'scripts', 'check.sh'), 'echo ran >> "$TMPDIR/runs"; [ ! -f broken ]\n');
  sh('git init -q && git add -A && git -c user.name=t -c user.email=t@example.com commit -qm x');
  const stop = (remote = 'true') => spawnSync('bash', [join(REPO, '.claude', 'hooks', 'on-stop.sh')],
    { encoding: 'utf8', env: { ...process.env, CLAUDE_CODE_REMOTE: remote, CLAUDE_PROJECT_DIR: dir, TMPDIR: join(dir, '.git') } }).status;
  assert.equal(stop('false'), 0, 'local sessions are never held');
  assert.equal(stop(), 0);
  assert.equal(stop(), 0);
  assert.equal(readFileSync(join(dir, '.git', 'runs'), 'utf8'), 'ran\n', 'unchanged code is not re-checked');
  writeFileSync(join(dir, 'untracked'), '1');
  assert.equal(stop(), 0);
  writeFileSync(join(dir, 'untracked'), '2');
  assert.equal(stop(), 0);
  assert.equal(readFileSync(join(dir, '.git', 'runs'), 'utf8'), 'ran\n'.repeat(3), 'an edit to an untracked file is re-checked');
  writeFileSync(join(dir, 'broken'), '');
  assert.deepEqual([stop(), stop(), stop(), stop()], [2, 2, 2, 0]);
  rmSync(dir, { recursive: true, force: true });
});
