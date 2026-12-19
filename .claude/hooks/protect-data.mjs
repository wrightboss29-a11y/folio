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
  // provider-credentials.json (backend/credentials.py) and vapid-private.pem (backend/push.py) live in
  // the data folder, which is not always named data/ (macOS: ~/Library/Application Support/Folio).
  { re: /(^|[\\/])([\w.-]*credentials?|secrets?)\.json$/i, why: 'a credentials file' },
  { re: /(^|[\\/])vapid[-_]private\.pem$/i, why: 'the Web Push private key' },
];
const WRITE_VERBS = new RegExp([
  // shell and PowerShell commands that change or delete files
  '(^|[\\s;&|(])(rm|rmdir|rd|del|erase|mv|move|ren|cp|copy|tee|truncate|shred|dd|unlink|chmod|chown|sqlite3|install',
  'ri|ni|Remove-Item|Move-Item|Copy-Item|Rename-Item|New-Item|Set-Content|Add-Content|Clear-Content|Out-File)(\\s|$)',
  'sed\\s+-i', '>{1,2}\\s*\\S',
  // scripting one-liners
  '\\.write_text|\\.write_bytes|open\\([^)]*[\'"][wa]',
  '\\b(write|append|copy)File(Sync)?\\b|createWriteStream|\\b(unlink|rm|rename)Sync\\b|shutil\\.(copy|move|rmtree)|os\\.(remove|rename|unlink)|\\.unlink\\(',
].join('|'), 'i');
// Deleting or moving the data folder itself ("rm -rf data") names no file inside it.
const DESTROYS = /(^|[\s;&|(])(rm|rmdir|rd|del|erase|mv|ri|Remove-Item|Move-Item|Rename-Item)(\s|$)/i;
const BARE_DATA = /^(\.{1,2}[\\/])*data[\\/]*$/;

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
    // Split on quotes, commas and "=" too, so paths inside "python -c ..." and --data-dir=... are seen.
    const tokens = command.split(/[\s;&|<>()'",=`]+/);
    for (const token of tokens) {
      if (!token || isTemp(token)) continue;
      const rule = hit(token);
      if (rule) block(`a shell command that writes near ${rule.why} (${token})`);
    }
    if (DESTROYS.test(command) && tokens.some(t => BARE_DATA.test(t)))
      block('a shell command that deletes or moves the runtime data folder');
  }
}
process.exit(0);
