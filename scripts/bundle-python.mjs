#!/usr/bin/env node
// Puts a standalone Python (python-build-standalone, fetched and checksum-verified by uv) with Folio's packages in
// src-tauri/python-runtime/, which the packagers copy into the desktop app. The app then needs no Python installed.
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, renameSync, rmSync } from 'node:fs';

// Nothing Folio imports: test suites, caches, the Tk GUI kit, headers and static libraries.
const UNUSED = /^(tests?|__pycache__|idlelib|tkinter|turtledemo|ensurepip|include|share|tcl|tk[\d.]*|tcl[\d.]*|pip|itcl.*|thread[\d.]+)$/i;
function prune(dir) {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, e.name);
    if (e.isDirectory() ? UNUSED.test(e.name) : /\.(a|pdb)$/.test(e.name)) rmSync(path, { recursive: true, force: true });
    else if (e.isDirectory()) prune(path);
  }
}
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const out = join(root, 'src-tauri', 'python-runtime');
const isWin = process.platform === 'win32';
// The Mac app is universal, so it carries one runtime per processor, named as `uname -m` prints it.
const targets = process.platform === 'darwin' ? [['arm64', 'macos-aarch64'], ['x86_64', 'macos-x86_64']]
  : isWin ? [['', 'windows-x86_64']] : [['x86_64', 'linux-x86_64-gnu']];
const run = (cmd, args, optional) => {
  console.log(`> ${cmd} ${args.join(' ')}`);
  const ok = spawnSync(cmd, args, { stdio: 'inherit' }).status === 0;
  if (!ok && !optional) process.exit(1);
  return ok;
};

rmSync(out, { recursive: true, force: true });
mkdirSync(out, { recursive: true });
for (const [name, platform] of targets) {
  const work = mkdtempSync(join(root, 'src-tauri', 'python-download-'));
  run('uv', ['python', 'install', `cpython-3.12-${platform}`, '--install-dir', work, '--no-bin']);
  const found = readdirSync(work).find(d => d.startsWith('cpython-3.12.'));
  const home = name ? join(out, name) : out;
  if (name) renameSync(join(work, found), home);
  else { rmSync(out, { recursive: true }); renameSync(join(work, found), out); }
  rmSync(work, { recursive: true, force: true });
  const python = isWin ? join(home, 'python.exe') : join(home, 'bin', 'python3');
  if (!existsSync(python)) { console.error(`No interpreter at ${python}`); process.exit(1); }
  const install = ['pip', 'install', '--python', python, '--break-system-packages'];
  // pywebpush (optional Web Push) can fail to build; everything else is required.
  if (!run('uv', [...install, '-r', join(root, 'requirements.txt')], true))
    run('uv', [...install, 'trafilatura>=2.3.1,<2.4', 'tzdata>=2025.2', 'exchange-calendars>=4.13.4,<5', 'alpaca-py==0.45.0', 'pypdf>=6.0,<7']);
  prune(home);
  run(python, ['-B', '-c', 'import sqlite3, ssl, exchange_calendars, trafilatura, pypdf, zoneinfo; zoneinfo.ZoneInfo("America/New_York")']);
}
console.log(`Bundled Python ready in ${out}`);
