#!/usr/bin/env node
// Runs the frontend tests the way AGENTS.md and CI do: TZ=America/New_York (the calendar
// tests assume Eastern time), on any OS. Pass test files to run only those.
import { spawnSync } from 'node:child_process';
import { readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const files = process.argv.length > 2 ? process.argv.slice(2)
  : readdirSync(join(root, 'tests')).filter(f => f.endsWith('.test.mjs')).sort().map(f => join('tests', f));
const r = spawnSync(process.execPath, ['--experimental-strip-types', '--test', ...files], { cwd: root, stdio: 'inherit', env: { ...process.env, TZ: 'America/New_York' } });
process.exit(r.status ?? 1);
