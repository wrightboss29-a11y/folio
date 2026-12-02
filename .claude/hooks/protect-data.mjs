#!/usr/bin/env node
// PreToolUse guard: block file edits and shell writes that touch Folio's runtime
// data, databases or secrets. Exit code 2 blocks the tool call and shows the
// reason to Claude. Temporary folders (throwaway --data-dir) are allowed.
import { tmpdir } from 'node:os';
import { resolve, sep } from 'node:path';

const PROTECTED = [
  { re: /(^|[\\/])data[\\/]/, why: 'the runtime data folder' },
  { re: /\.(sqlite3?|db)(-wal|-shm|-journal)?$/i, why: 'a database file' },
  { re: /(^|[\\/])access-key\.txt$/, why: 'the device access key' },
  { re: /(^|[\\/])\.env(\.(?!example$)[^\\/]*)?$/, why: 'an environment secrets file' },
  { re: /(^|[\\/])(credentials|secrets?)\.json$/i, why: 'a credentials file' },
];
const WRITE_VERBS = /(^|[\s;&|(])(rm|mv|cp|tee|truncate|shred|dd|unlink|chmod|chown|sqlite3|install)(\s|$)|sed\s+-i|>{1,2}\s*\S|\.write_text|\.write_bytes|open\([^)]*['"][wa]/;

const tempRoots = [tmpdir(), '/tmp', process.env.TEMP, process.env.TMP]
  .filter(Boolean).map(p => resolve(p) + sep);
const isTemp = p => { try { const full = resolve(p); return tempRoots.some(root => full.startsWith(root)); } catch { return false; } };
const hit = p => PROTECTED.find(rule => rule.re.test(p.replace(/["']/g, '')));

function block(reason) {
  process.stderr.write(`Blocked by Folio data protection: ${reason}. ` +
    'AGENTS.md forbids touching runtime data, databases and secrets. ' +
    'Use a throwaway --data-dir under a temp folder instead.\n');
  process.exit(2);
}

let raw = '';
for await (const chunk of process.stdin) raw += chunk;
let input = {};
try { input = JSON.parse(raw || '{}'); } catch { process.exit(0); }
const tool = input.tool_name || '';
const args = input.tool_input || {};

if (['Edit', 'Write', 'NotebookEdit', 'MultiEdit'].includes(tool)) {
  const path = String(args.file_path || args.notebook_path || '');
  const rule = path && !isTemp(path) && hit(path);
  if (rule) block(`${tool} on ${rule.why} (${path})`);
} else if (tool === 'Bash' || tool === 'PowerShell') {
  const command = String(args.command || '');
  if (WRITE_VERBS.test(command)) {
    for (const token of command.split(/[\s;&|<>()]+/)) {
      if (!token || isTemp(token)) continue;
      const rule = hit(token);
      if (rule) block(`a shell command that writes near ${rule.why} (${token})`);
    }
  }
}
process.exit(0);
