#!/usr/bin/env node
// PostToolUse check after Edit/Write:
//  1. Line endings: if a tracked file was all-CRLF (or all-LF) at HEAD and is now
//     the other style, report it so the whole-file rewrite is undone.
//  2. Python: syntax-check edited .py files.
//  3. JSON: parse edited .json files.
// Exit code 2 sends the message back to Claude; it does not undo the edit.
import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, relative } from 'node:path';

let raw = '';
for await (const chunk of process.stdin) raw += chunk;
let input = {};
try { input = JSON.parse(raw || '{}'); } catch { process.exit(0); }
const file = String(input.tool_input?.file_path || input.tool_response?.filePath || '');
if (!file || !existsSync(file)) process.exit(0);

const problems = [];
const style = text => {
  const crlf = (text.match(/\r\n/g) || []).length;
  const lf = (text.match(/\n/g) || []).length - crlf;
  return crlf && !lf ? 'CRLF' : lf && !crlf ? 'LF' : crlf && lf ? 'mixed' : 'none';
};

// 1. Line endings versus the committed version.
const git = (args, cwd) => spawnSync('git', args, { cwd, encoding: 'buffer', maxBuffer: 64 * 1024 * 1024 });
const top = git(['rev-parse', '--show-toplevel'], dirname(file));
if (top.status === 0) {
  const root = top.stdout.toString().trim();
  const rel = relative(root, file).split('\\').join('/');
  const head = git(['show', `HEAD:${rel}`], root);
  if (head.status === 0) {
    const before = style(head.stdout.toString('latin1'));
    const after = style(readFileSync(file).toString('latin1'));
    if ((before === 'CRLF' || before === 'LF') && after !== before && after !== 'none')
      problems.push(`${rel}: line endings changed from ${before} to ${after}. ` +
        `Restore ${before} (e.g. rewrite with newline='' in Python) so the diff only shows real changes.`);
  }
}

// 2. Python syntax.
if (/\.py$/.test(file)) {
  // compile() checks the syntax without writing a __pycache__ file next to the source, as py_compile does.
  const check = 'import sys\ntry: compile(open(sys.argv[1], "rb").read(), sys.argv[1], "exec")\n' +
    'except SyntaxError as e: sys.exit(f"{e.filename}:{e.lineno}: {e.msg}")';
  const candidates = process.platform === 'win32' ? [['py', ['-3']], ['python', []]] : [['python3', []], ['python', []]];
  for (const [cmd, pre] of candidates) {
    const r = spawnSync(cmd, [...pre, '-c', check, file], { encoding: 'utf8' });
    if (r.error) continue;
    if (r.status !== 0) problems.push(`Python syntax error:\n${(r.stderr || r.stdout).trim()}`);
    break;
  }
}

// 3. JSON validity.
if (/\.json$/.test(file)) {
  try { JSON.parse(readFileSync(file, 'utf8')); }
  catch (e) { problems.push(`${file} is not valid JSON: ${e.message}`); }
}

if (problems.length) {
  process.stderr.write(problems.join('\n') + '\n');
  process.exit(2);
}
process.exit(0);
