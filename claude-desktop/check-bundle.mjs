#!/usr/bin/env node
// Checks a built Claude desktop-app bundle (claude-desktop/pub) before it is published.
// build.mjs and build.sh run it after package.py; /desktop-release reports its output.
//
//   node claude-desktop/check-bundle.mjs [--dir claude-desktop/pub] [--json]
//        [--no-source-compare] [--max-mb 60]
//
// Exit code 0: every check passed. 1: at least one check failed (or the bundle is missing).
// Warnings (for example more than 256 files, the limit of one publish_files call) never fail.
import { createHash } from 'node:crypto';
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, '..');

// File names that must never be inside a published bundle (AGENTS.md: runtime data and secrets).
const FORBIDDEN_NAME = [
  [/(^|\/)data\//, 'a data/ folder'],
  [/\.(sqlite3?|db)(-wal|-shm|-journal)?(\.txt)?$/i, 'a database file'],
  [/(^|\/)access-key\.txt$/, 'the device access key'],
  [/(^|\/)\.env(\.(?!example$)[^/]*)?$/, 'an environment secrets file'],
  [/(^|\/)(provider-)?(credentials|secrets?)\.json$/i, 'a credentials file'],
  [/\.(pem|key|p12|pfx)$/i, 'a private key file'],
];
const PRIVATE_KEY_BLOCK = /-----BEGIN [A-Z ]*PRIVATE KEY-----/;
const TEXT_EXT = /\.(html|js|css|json|txt|svg|py|webmanifest|md)$/i;
const PUBLISH_LIMITS = { files: 256, fileMb: 32, totalMb: 64 };

function walk(dir) {
  const out = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = join(dir, entry.name);
    if (entry.isDirectory()) out.push(...walk(full));
    else if (entry.isFile()) out.push(full);
  }
  return out;
}
const posix = p => p.split(sep).join('/');
const kb = n => `${(n / 1024).toFixed(n < 10240 ? 1 : 0)} KB`;
const mb = n => `${(n / 1048576).toFixed(2)} MB`;

/**
 * Inspect a bundle directory.
 * @param {string} dir bundle directory (claude-desktop/pub)
 * @param {{root?: string, compareSource?: boolean, maxMb?: number}} [opts]
 * @returns {{ok: boolean, checks: {name: string, ok: boolean, detail: string}[], warnings: string[], sizes: object}}
 */
export function checkBundle(dir, opts = {}) {
  const root = opts.root ?? ROOT;
  const compareSource = opts.compareSource ?? existsSync(join(root, 'backend', 'server.py'));
  const maxMb = opts.maxMb ?? PUBLISH_LIMITS.totalMb;
  const checks = [], warnings = [];
  const add = (name, ok, detail = '') => checks.push({ name, ok: !!ok, detail });
  const base = resolve(dir);
  if (!existsSync(base) || !statSync(base).isDirectory()) {
    add('bundle folder exists', false, `${dir} not found; run node claude-desktop/build.mjs first`);
    return { ok: false, checks, warnings, sizes: {} };
  }
  const files = walk(base).map(f => ({ rel: posix(relative(base, f)), full: f, size: statSync(f).size }));
  const byRel = new Map(files.map(f => [f.rel, f]));
  const read = rel => readFileSync(join(base, rel), 'utf8');

  // 1. index.html: Claude artifact manifest, shell script, app loader, stylesheet.
  let html = '';
  if (!byRel.has('index.html')) add('index.html present', false, 'missing');
  else {
    html = read('index.html');
    add('index.html has the artifact manifest', /id="claude-artifacts-manifest"/.test(html) && /"full-access"/.test(html),
      'needs <script id="claude-artifacts-manifest"> with the full-access permission');
    add('index.html loads the shell', /src="\.\/folio-claude\/folio-claude\.js"/.test(html), 'needs ./folio-claude/folio-claude.js');
    add('index.html has no module script left', !/<script[^>]*type="module"/.test(html),
      'package.py should have replaced the Vite module script with the folio-app loader');
    add('index.html has no web-app manifest link', !/rel="manifest"/.test(html), 'the PWA manifest is not used inside Claude');
    const loader = html.match(/id="folio-app"[^>]*data-src="([^"]+)"/);
    add('folio-app points at an existing script', !!loader && byRel.has(loader[1].replace(/^\.\//, '')),
      loader ? `${loader[1]} not found in the bundle` : 'no <script id="folio-app" data-src=...>');
    const css = [...html.matchAll(/<link[^>]*rel="stylesheet"[^>]*href="([^"]+)"/g)].map(m => m[1]);
    add('every stylesheet link resolves', css.length > 0 && css.every(h => byRel.has(h.replace(/^\.\//, ''))),
      css.length ? `missing: ${css.filter(h => !byRel.has(h.replace(/^\.\//, ''))).join(', ')}` : 'no stylesheet linked');
  }

  // 2. folio-src manifest: lists the service, requirements, and every listed file exists as .txt.
  let manifest = null;
  if (!byRel.has('folio-src/manifest.json')) add('folio-src/manifest.json present', false, 'missing');
  else {
    try { manifest = JSON.parse(read('folio-src/manifest.json')); } catch (e) { add('manifest.json is valid JSON', false, e.message); }
  }
  if (manifest) {
    const list = Array.isArray(manifest.files) ? manifest.files : [];
    add('manifest lists backend/server.py', list.includes('backend/server.py'), 'backend/server.py is not in manifest.files');
    add('manifest lists requirements.txt', list.includes('requirements.txt'), 'requirements.txt is not in manifest.files');
    add('manifest has a version', /^\d+\.\d+\.\d+-[0-9a-f]{10}$/.test(manifest.version || ''), `version is ${JSON.stringify(manifest.version)}`);
    const missing = list.filter(f => !byRel.has(`folio-src/${f}.txt`));
    add('every manifest file is served as .txt', list.length > 0 && missing.length === 0,
      missing.length ? `missing ${missing.slice(0, 5).join(', ')}${missing.length > 5 ? ` (+${missing.length - 5})` : ''}` : 'manifest.files is empty');
    const extra = files.filter(f => f.rel.startsWith('folio-src/') && f.rel !== 'folio-src/manifest.json' &&
      !list.includes(f.rel.slice('folio-src/'.length).replace(/\.txt$/, '')));
    add('folio-src has nothing the manifest does not list', extra.length === 0, extra.map(f => f.rel).slice(0, 5).join(', '));
    const rawPy = files.filter(f => f.rel.startsWith('folio-src/') && /\.py$/.test(f.rel));
    add('Python is served as .py.txt only', rawPy.length === 0, rawPy.map(f => f.rel).slice(0, 5).join(', '));
    // The version is a hash of the listed files (see package.py); recompute it from the bundle.
    if (missing.length === 0 && list.length) {
      const h = createHash('sha256');
      for (const f of list) { h.update(Buffer.from(f)); h.update(readFileSync(join(base, 'folio-src', `${f}.txt`))); }
      const expected = h.digest('hex').slice(0, 10);
      add('manifest version matches the bundled sources', (manifest.version || '').endsWith(`-${expected}`),
        `version ${manifest.version} but the bundled files hash to ...-${expected}`);
      if (compareSource) {
        const stale = list.filter(f => !existsSync(join(root, f)) || !readFileSync(join(root, f)).equals(readFileSync(join(base, 'folio-src', `${f}.txt`))));
        add('bundled sources match the working tree', stale.length === 0,
          `stale: ${stale.slice(0, 5).join(', ')}${stale.length > 5 ? ` (+${stale.length - 5})` : ''}; rebuild with node claude-desktop/build.mjs`);
      }
    }
  }

  // 3. Shell and bridge.
  add('folio-claude/folio-claude.js present', byRel.has('folio-claude/folio-claude.js'), 'missing');
  add('folio-claude/bridge.py.txt present', byRel.has('folio-claude/bridge.py.txt') && byRel.get('folio-claude/bridge.py.txt').size > 0, 'missing or empty');

  // 4. Assets: chunk references resolve, dark theme is present, no invert() theme.
  const assets = files.filter(f => f.rel.startsWith('assets/'));
  const cssFiles = assets.filter(f => f.rel.endsWith('.css'));
  const jsFiles = assets.filter(f => f.rel.endsWith('.js'));
  add('assets contain JavaScript and CSS', jsFiles.length > 0 && cssFiles.length > 0, `${jsFiles.length} js, ${cssFiles.length} css`);
  const darkRules = cssFiles.reduce((n, f) => n + (read(f.rel).match(/html\[data-theme=["']?dark["']?\]/g) || []).length, 0);
  add('CSS has html[data-theme=dark] rules', darkRules > 0, 'the generated dark theme is missing (scripts/dark-theme.mjs)');
  const inverted = cssFiles.filter(f => /invert\((?!0(?:%|\.0+)?\))/.test(read(f.rel)));
  add('CSS has no filter: invert() theme', inverted.length === 0, inverted.map(f => f.rel).join(', '));
  const dangling = new Set();
  for (const f of jsFiles) {
    for (const m of read(f.rel).matchAll(/"\.\/([A-Za-z0-9_.-]+\.(?:js|css))"/g)) if (!byRel.has(`assets/${m[1]}`)) dangling.add(m[1]);
  }
  add('script chunk references resolve', dangling.size === 0, `missing chunks: ${[...dangling].slice(0, 5).join(', ')}`);

  // 5. Nothing private in the bundle.
  const leaks = [];
  for (const f of files) {
    const rule = FORBIDDEN_NAME.find(([re]) => re.test(f.rel));
    if (rule) leaks.push(`${f.rel} (${rule[1]})`);
    else if (TEXT_EXT.test(f.rel) && f.size < 5_000_000 && PRIVATE_KEY_BLOCK.test(readFileSync(f.full, 'utf8'))) leaks.push(`${f.rel} (private key block)`);
  }
  add('no data, database, key or .env files', leaks.length === 0, leaks.slice(0, 5).join('; '));

  // 6. Size report.
  const total = files.reduce((n, f) => n + f.size, 0);
  const section = prefix => files.filter(f => f.rel.startsWith(prefix)).reduce((n, f) => n + f.size, 0);
  const sizes = {
    files: files.length, totalBytes: total, assetsBytes: section('assets/'), serviceSourceBytes: section('folio-src/'),
    shellBytes: section('folio-claude/'), largest: [...files].sort((a, b) => b.size - a.size).slice(0, 5).map(f => ({ file: f.rel, bytes: f.size })),
  };
  add('bundle fits one publish', total <= maxMb * 1048576 && files.every(f => f.size <= PUBLISH_LIMITS.fileMb * 1048576),
    `${mb(total)} total (limit ${maxMb} MB), largest file ${mb(sizes.largest[0]?.bytes ?? 0)} (limit ${PUBLISH_LIMITS.fileMb} MB)`);
  if (files.length > PUBLISH_LIMITS.files) warnings.push(`${files.length} files: one publish_files call takes at most ${PUBLISH_LIMITS.files}; send the rest in a later patch call.`);

  return { ok: checks.every(c => c.ok), checks, warnings, sizes };
}

function main() {
  const argv = process.argv.slice(2);
  const opt = (name, fallback) => { const i = argv.indexOf(name); return i >= 0 && argv[i + 1] ? argv[i + 1] : fallback; };
  const dir = resolve(opt('--dir', join(HERE, 'pub')));
  const result = checkBundle(dir, { compareSource: argv.includes('--no-source-compare') ? false : undefined, maxMb: Number(opt('--max-mb', PUBLISH_LIMITS.totalMb)) });
  if (argv.includes('--json')) console.log(JSON.stringify(result, null, 1));
  else {
    console.log(`Bundle check: ${dir}`);
    for (const c of result.checks) console.log(`  ${c.ok ? 'ok  ' : 'FAIL'} ${c.name}${c.ok || !c.detail ? '' : ` -> ${c.detail}`}`);
    for (const w of result.warnings) console.log(`  warn ${w}`);
    const s = result.sizes;
    if (s.files) {
      console.log(`Size: ${s.files} files, ${mb(s.totalBytes)} (assets ${kb(s.assetsBytes)}, service source ${kb(s.serviceSourceBytes)}, shell ${kb(s.shellBytes)})`);
      console.log(`Largest: ${s.largest.map(f => `${f.file} ${kb(f.bytes)}`).join(', ')}`);
    }
    console.log(result.ok ? 'Bundle check passed.' : `Bundle check FAILED (${result.checks.filter(c => !c.ok).length} problem(s)).`);
  }
  process.exit(result.ok ? 0 : 1);
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) main();
