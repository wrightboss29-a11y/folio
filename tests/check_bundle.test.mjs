import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { checkBundle } from '../claude-desktop/check-bundle.mjs';

const REPO = join(dirname(fileURLToPath(import.meta.url)), '..');
const SCRIPT = join(REPO, 'claude-desktop', 'check-bundle.mjs');
const SOURCES = { 'backend/server.py': 'print("server")\n', 'backend/store.py': 'print("store")\n', 'requirements.txt': 'pypdf\n' };
const temp = [];
const cleanup = () => temp.forEach(d => rmSync(d, { recursive: true, force: true }));
process.on('exit', cleanup);

// A minimal bundle with the same shape claude-desktop/package.py produces.
function makeBundle(edit = () => {}) {
  const dir = mkdtempSync(join(tmpdir(), 'folio-bundle-test-'));
  temp.push(dir);
  const put = (rel, text) => { mkdirSync(dirname(join(dir, rel)), { recursive: true }); writeFileSync(join(dir, rel), text); };
  const files = Object.keys(SOURCES);
  const hash = createHash('sha256');
  for (const f of files) { hash.update(Buffer.from(f)); hash.update(Buffer.from(SOURCES[f])); put(`folio-src/${f}.txt`, SOURCES[f]); }
  put('folio-src/manifest.json', JSON.stringify({ version: `0.3.0-${hash.digest('hex').slice(0, 10)}`, files }));
  put('index.html', '<!doctype html><html><head><title>Folio</title>' +
    '<script type="application/json" id="claude-artifacts-manifest">{"permissions": ["full-access"]}</script>\n' +
    '<script src="./folio-claude/folio-claude.js"></script>\n' +
    '<script type="text/plain" id="folio-app" data-src="./assets/index-abc.js"></script>\n' +
    '<link rel="stylesheet" crossorigin href="./assets/index-abc.css"></head><body><div id="root"></div></body></html>');
  put('assets/index-abc.js', 'import("./Lazy-def.js");');
  put('assets/Lazy-def.js', 'export default 1;');
  put('assets/index-abc.css', 'body{color:#222}html[data-theme=dark] body{color:#eee}');
  put('folio-claude/folio-claude.js', '// shell');
  put('folio-claude/bridge.py.txt', '# bridge');
  edit({ dir, put });
  return dir;
}
const failed = result => result.checks.filter(c => !c.ok).map(c => c.name);
// root: a folder with none of the sources, so the working-tree comparison is skipped.
const run = (dir, opts = {}) => checkBundle(dir, { root: join(dir, 'no-root'), compareSource: false, ...opts });

test('a well-formed bundle passes every check and reports its size', () => {
  const result = run(makeBundle());
  assert.deepEqual(failed(result), []);
  assert.equal(result.ok, true);
  assert.ok(result.sizes.files >= 10 && result.sizes.totalBytes > 0);
});

test('a missing bundle folder fails with a hint to build first', () => {
  const result = checkBundle(join(tmpdir(), 'folio-bundle-does-not-exist'));
  assert.equal(result.ok, false);
  assert.match(result.checks[0].detail, /build\.mjs/);
});

test('index.html without the artifact manifest or shell script fails', () => {
  const dir = makeBundle(({ put }) => put('index.html', '<html><head></head><body></body></html>'));
  const names = failed(run(dir));
  assert.ok(names.includes('index.html has the artifact manifest'));
  assert.ok(names.includes('index.html loads the shell'));
  assert.ok(names.includes('folio-app points at an existing script'));
});

test('manifest must list server.py and requirements.txt, and every file must exist as .txt', () => {
  const noServer = makeBundle(({ put }) => put('folio-src/manifest.json', JSON.stringify({ version: '0.3.0-0123456789', files: ['backend/store.py', 'requirements.txt'] })));
  assert.ok(failed(run(noServer)).includes('manifest lists backend/server.py'));
  const missingFile = makeBundle(({ put }) => put('folio-src/manifest.json', JSON.stringify({ version: '0.3.0-0123456789', files: [...Object.keys(SOURCES), 'backend/ghost.py'] })));
  assert.ok(failed(run(missingFile)).includes('every manifest file is served as .txt'));
});

test('a tampered source file no longer matches the manifest version', () => {
  const dir = makeBundle(({ put }) => put('folio-src/backend/store.py.txt', 'print("changed")\n'));
  assert.ok(failed(run(dir)).includes('manifest version matches the bundled sources'));
});

test('bundled sources are compared with the working tree when a source root is given', () => {
  const root = mkdtempSync(join(tmpdir(), 'folio-bundle-root-'));
  temp.push(root);
  for (const [f, text] of Object.entries(SOURCES)) { mkdirSync(dirname(join(root, f)), { recursive: true }); writeFileSync(join(root, f), text); }
  const dir = makeBundle();
  assert.equal(checkBundle(dir, { root, compareSource: true }).ok, true);
  writeFileSync(join(root, 'backend/server.py'), 'print("edited after the build")\n');
  const names = failed(checkBundle(dir, { root, compareSource: true }));
  assert.deepEqual(names, ['bundled sources match the working tree']);
});

test('raw .py files in folio-src are rejected (Claude serves them as .py.txt)', () => {
  const dir = makeBundle(({ put }) => put('folio-src/backend/server.py', 'print()'));
  const names = failed(run(dir));
  assert.ok(names.includes('Python is served as .py.txt only'));
});

test('dark theme must be present and invert() themes are rejected', () => {
  const noDark = makeBundle(({ put }) => put('assets/index-abc.css', 'body{color:#222}'));
  assert.ok(failed(run(noDark)).includes('CSS has html[data-theme=dark] rules'));
  const inverted = makeBundle(({ put }) => put('assets/index-abc.css', 'html[data-theme="dark"]{filter:invert(1) hue-rotate(180deg)}'));
  const names = failed(run(inverted));
  assert.ok(names.includes('CSS has no filter: invert() theme'));
  assert.ok(!names.includes('CSS has html[data-theme=dark] rules'), 'the quoted selector form counts as dark rules');
  const harmless = makeBundle(({ put }) => put('assets/index-abc.css', 'html[data-theme=dark] img{filter:invert(0)}'));
  assert.deepEqual(failed(run(harmless)), []);
});

test('a lazy chunk that is not in the bundle is reported', () => {
  const dir = makeBundle(({ put }) => put('assets/index-abc.js', 'import("./Lazy-def.js");import("./Gone-123.js");'));
  const result = run(dir);
  assert.deepEqual(failed(result), ['script chunk references resolve']);
  assert.match(result.checks.find(c => !c.ok).detail, /Gone-123\.js/);
});

test('data, database, key and .env files anywhere in the bundle are rejected', () => {
  for (const rel of ['data/folio.sqlite3', 'folio.db', 'folio-src/access-key.txt', 'assets/.env', 'provider-credentials.json', 'tls/server.pem']) {
    const dir = makeBundle(({ put }) => put(rel, 'x'));
    assert.ok(failed(run(dir)).includes('no data, database, key or .env files'), `${rel} should be rejected`);
  }
  const keyed = makeBundle(({ put }) => put('assets/notes.txt', '-----BEGIN PRIVATE KEY-----\nabc\n'));
  assert.ok(failed(run(keyed)).includes('no data, database, key or .env files'));
  const example = makeBundle(({ put }) => put('assets/.env.example', 'A=\n'));
  assert.ok(!failed(run(example)).includes('no data, database, key or .env files'), '.env.example is allowed');
});

test('a bundle over the size limit fails and more than 256 files only warns', () => {
  const dir = makeBundle();
  assert.ok(failed(run(dir, { maxMb: 0.00001 })).includes('bundle fits one publish'));
  const many = makeBundle(({ put }) => { for (let i = 0; i < 260; i++) put(`assets/chunk-${i}.js`, '1'); });
  const result = run(many);
  assert.equal(result.ok, true);
  assert.match(result.warnings.join(' '), /256/);
});

test('the command line exits 0 for a good bundle and 1 for a bad one', () => {
  const good = spawnSync(process.execPath, [SCRIPT, '--dir', makeBundle(), '--no-source-compare'], { encoding: 'utf8' });
  assert.equal(good.status, 0, good.stdout + good.stderr);
  assert.match(good.stdout, /Bundle check passed/);
  const bad = spawnSync(process.execPath, [SCRIPT, '--dir', makeBundle(({ put }) => put('folio.sqlite3', 'x')), '--no-source-compare'], { encoding: 'utf8' });
  assert.equal(bad.status, 1);
  assert.match(bad.stdout, /FAIL no data, database, key or \.env files/);
  const json = spawnSync(process.execPath, [SCRIPT, '--dir', makeBundle(), '--no-source-compare', '--json'], { encoding: 'utf8' });
  assert.equal(JSON.parse(json.stdout).ok, true);
});

test('the real bundle in claude-desktop/pub passes when it has been built', { skip: !existsSync(join(REPO, 'claude-desktop', 'pub', 'index.html')) && 'claude-desktop/pub not built (run node claude-desktop/build.mjs)' }, () => {
  const result = checkBundle(join(REPO, 'claude-desktop', 'pub'), { compareSource: false });
  assert.deepEqual(failed(result), []);
  const manifest = JSON.parse(readFileSync(join(REPO, 'claude-desktop', 'pub', 'folio-src', 'manifest.json'), 'utf8'));
  assert.ok(manifest.files.includes('backend/server.py'));
});
