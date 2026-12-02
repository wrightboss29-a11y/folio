import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { preflightProblems } from '../scripts/desktop-preflight.mjs';

function fixture() {
  const root = mkdtempSync(join(tmpdir(), 'folio-preflight-'));
  const put = (file, body = 'x') => { mkdirSync(join(root, file, '..'), { recursive: true }); writeFileSync(join(root, file), body); };
  put('package.json', '{"version":"1.2.3"}');
  put('src-tauri/tauri.conf.json', '{"version":"1.2.3","bundle":{"icon":["icons/icon.ico"]}}');
  put('src-tauri/Cargo.toml', '[package]\nname = "x"\nversion = "1.2.3"\n');
  put('src-tauri/icons/icon.ico');
  put('scripts/open_folio_mac.py', "return payload.get('ok') is True and payload.get('version') == '1.2.3'");
  put('dist/index.html');
  put('dist/assets/app.js');
  return { root, put };
}

test('preflight passes for a complete tree and names every missing input', () => {
  const { root, put } = fixture();
  try {
    assert.deepEqual(preflightProblems(root), []);
    assert.equal(preflightProblems(root, { monitor: true }).length, 4, 'the staged monitor is missing');
    for (const file of ['backend/server.py', 'dist/index.html', 'scripts/Open Folio.command', 'scripts/open_folio_mac.py']) put(`src-tauri/folio-monitor/${file}`);
    assert.deepEqual(preflightProblems(root, { monitor: true }), []);
    put('src-tauri/Cargo.toml', '[package]\nversion = "9.9.9"\n');
    assert.match(preflightProblems(root).join('\n'), /versions differ/);
    rmSync(join(root, 'dist'), { recursive: true });
    assert.match(preflightProblems(root).join('\n'), /dist\/index\.html is missing/);
  } finally { rmSync(root, { recursive: true, force: true }); }
});

test('the real repository passes the preflight once built', () => {
  const root = join(import.meta.dirname, '..');
  const problems = preflightProblems(root).filter(p => !p.startsWith('dist/'));
  assert.deepEqual(problems, []);
});
