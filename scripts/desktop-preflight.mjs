#!/usr/bin/env node
// Fails fast, before the slow Tauri build, when the installer inputs are wrong.
//   node scripts/desktop-preflight.mjs            frontend build, icons, matching versions
//   node scripts/desktop-preflight.mjs --monitor  also the staged service the desktop apps bundle
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const text = (root, file) => readFileSync(join(root, file), 'utf8');

export function preflightProblems(root, { monitor = false } = {}) {
  const problems = [];
  const need = (file, why) => { if (!existsSync(join(root, file))) problems.push(`${file} is missing (${why})`); };

  need('dist/index.html', 'run pnpm build first');
  if (!existsSync(join(root, 'dist/assets')) || !readdirSync(join(root, 'dist/assets')).some(f => f.endsWith('.js'))) problems.push('dist/assets has no .js files (the frontend build did not finish)');

  const tauri = JSON.parse(text(root, 'src-tauri/tauri.conf.json'));
  for (const icon of tauri.bundle?.icon ?? []) need(`src-tauri/${icon}`, 'listed in tauri.conf.json bundle.icon');

  const versions = {
    'package.json': JSON.parse(text(root, 'package.json')).version,
    'src-tauri/tauri.conf.json': tauri.version,
    'src-tauri/Cargo.toml': /^version\s*=\s*"([^"]+)"/m.exec(text(root, 'src-tauri/Cargo.toml'))?.[1],
    // The launcher only reuses a running monitor whose /api/health reports this exact version.
    'scripts/open_folio_mac.py': /payload\.get\('version'\)\s*==\s*'([^']+)'/.exec(text(root, 'scripts/open_folio_mac.py'))?.[1],
  };
  if (new Set(Object.values(versions)).size !== 1) problems.push(`versions differ: ${JSON.stringify(versions)}`);

  if (monitor) {
    for (const file of ['backend/server.py', 'dist/index.html', 'scripts/Open Folio.command', 'scripts/open_folio_mac.py']) need(`src-tauri/folio-monitor/${file}`, 'the staged service inside the desktop app; run scripts/package_folio_mac.py --stage-monitor');
  }
  return problems;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const root = join(dirname(fileURLToPath(import.meta.url)), '..');
  const problems = preflightProblems(root, { monitor: process.argv.includes('--monitor') });
  if (problems.length) { console.error('Desktop preflight failed:\n- ' + problems.join('\n- ')); process.exit(1); }
  console.log('Desktop preflight passed.');
}
