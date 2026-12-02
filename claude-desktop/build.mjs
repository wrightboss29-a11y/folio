#!/usr/bin/env node
// Cross-platform equivalent of build.sh (works on Windows without bash):
// builds the Claude desktop-app bundle of Folio into claude-desktop/pub, then checks it.
import { spawnSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const isWin = process.platform === 'win32';
const run = (cmd, args) => {
  console.log(`> ${cmd} ${args.join(' ')}`);
  const r = spawnSync(cmd, args, { cwd: root, stdio: 'inherit', shell: isWin });
  if (r.status !== 0) process.exit(r.status ?? 1);
};
const python = () => {
  for (const [cmd, pre] of isWin ? [['py', ['-3']], ['python', []]] : [['python3', []], ['python', []]])
    if (spawnSync(cmd, [...pre, '--version'], { shell: isWin }).status === 0) return [cmd, pre];
  console.error('Python 3 not found'); process.exit(1);
};

run('pnpm', ['install', '--frozen-lockfile']);
run('npx', ['vite', 'build', '--base', './', '--outDir', 'claude-desktop/.dist', '--emptyOutDir']);
const [py, pre] = python();
run(py, [...pre, 'claude-desktop/package.py']);
// Fail the build when the bundle is incomplete or contains something private.
run(process.execPath, ['claude-desktop/check-bundle.mjs']);
