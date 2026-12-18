#!/usr/bin/env node
// Makes a portable copy of Folio (browser version: Python service + built screens) for Mac or Windows.
// It only wraps the existing packagers: scripts/package_folio_mac.py and scripts/package_folio_windows.py.
//   node scripts/package-portable.mjs mac|windows [--out FILE.zip] [--skip-build]
// Never includes data/, credentials or the database: the packagers copy backend/*.py, dist/ and launchers only.
import { spawnSync } from 'node:child_process';
import { cpSync, existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const isWin = process.platform === 'win32';
const [target, ...rest] = process.argv.slice(2);
if (target !== 'mac' && target !== 'windows') { console.error('Usage: node scripts/package-portable.mjs mac|windows [--out FILE.zip] [--skip-build]'); process.exit(2); }
const outIndex = rest.indexOf('--out');
const out = resolve(outIndex >= 0 && rest[outIndex + 1] ? rest[outIndex + 1] : join(root, '..', target === 'mac' ? 'Folio-Mac-portable.zip' : 'Folio-Windows-portable.zip'));
if (existsSync(out)) { console.error(`${out} already exists; move it away or pass --out with a new name.`); process.exit(1); }

const run = (cmd, args, cwd = root) => {
  console.log(`> ${cmd} ${args.join(' ')}`);
  const r = spawnSync(cmd, args, { cwd, stdio: 'inherit', shell: isWin });
  if (r.status !== 0) process.exit(r.status ?? 1);
};
const python = () => {
  for (const [cmd, pre] of isWin ? [['py', ['-3']], ['python', []]] : [['python3', []], ['python', []]])
    if (spawnSync(cmd, [...pre, '--version'], { shell: isWin }).status === 0) return [cmd, pre];
  console.error('Python 3 not found'); process.exit(1);
};

if (!rest.includes('--skip-build')) { run('npx', ['tsc', '-b']); run('npx', ['vite', 'build']); }
const [py, pre] = python();
if (target === 'mac') {
  run(py, [...pre, 'scripts/package_folio_mac.py', '--portable-zip', out]);
} else {
  // The Windows packager stages the monitor for the installer; add the double-click launcher and the guide, then zip.
  run(py, [...pre, 'scripts/package_folio_windows.py', '--stage-monitor']);
  const work = mkdtempSync(join(tmpdir(), 'folio-portable-'));
  try {
    const folder = join(work, 'Folio');
    cpSync(join(root, 'src-tauri', 'folio-monitor-windows'), folder, { recursive: true });
    rmSync(join(folder, '.folio-generated-windows-monitor'), { force: true });
    cpSync(join(root, 'scripts', 'Open-Folio-Windows.cmd'), join(folder, 'scripts', 'Open-Folio-Windows.cmd'));
    cpSync(join(root, 'START-WINDOWS.md'), join(folder, 'START-WINDOWS.md'));
    cpSync(join(root, 'docs', 'MAKE-A-COPY.md'), join(folder, 'MAKE-A-COPY.md'));
    run(py, [...pre, '-m', 'zipfile', '-c', out, 'Folio'], work);
  } finally { rmSync(work, { recursive: true, force: true }); }
}
console.log(`Portable ${target} copy: ${out}`);
