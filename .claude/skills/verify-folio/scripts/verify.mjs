#!/usr/bin/env node
// Folio verification: tests, type check, build, and a UI audit against an
// isolated service. Never touches data/ or a running Folio: the service runs on
// spare ports with a temporary --data-dir and --no-network.
//
//   node .claude/skills/verify-folio/scripts/verify.mjs [--quick] [--ui-only]
//        [--changed [BASE]] [--widths 1280,380] [--themes dark,light] [--out DIR]
//        [--summary FILE.md] [--api-port N] [--ui-port N] [--no-sample]
//   (parallel runs, e.g. several agents, must each pass their own two ports)
//
// --quick    tests + type check only (no build, no UI)
// --ui-only  build + UI audit only
// --changed  pick the checks from the files changed since BASE (default origin/main or main) plus
//            uncommitted and untracked files: backend/tests -> Python, src/scripts -> frontend tests
//            and type check, UI files -> build + UI audit (combine with --quick to skip the UI);
//            docs/tooling-only changes verify nothing and pass
// --no-sample  audit the empty state: skip seeding the temp data dir with the labelled TEST holdings
//            (ZZTEST1-3, "sample data" names, ~260 daily bars with source 'sample (test data)', plus a sold ZZTEST4, rules,
//            saved headlines/filings, alerts, notes and documents, all labelled "(test data)")
// --serve   build, seed the TEST sample data and keep the isolated service running for a look in a browser
//            (no tests, no audit; Ctrl+C stops it). With --ui-port 4173 it is at http://127.0.0.1:4173/
// --out DIR  screenshots, audit.json, summary.json and summary.md go there (upload it as a CI artifact);
//            --summary FILE.md writes the markdown elsewhere (GITHUB_STEP_SUMMARY is appended to when set)
// Exit code 0: everything passed. 1: a check failed. 2: the UI audit could not run (no Playwright,
// service did not start) and nothing else failed. The summary JSON is printed last.
import { spawn, spawnSync } from 'node:child_process';
import { appendFileSync, createReadStream, existsSync, mkdirSync, mkdtempSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { createServer, request } from 'node:http';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { extname, join, resolve, sep } from 'node:path';
import { classify, renderMarkdown } from './lib.mjs';

const ROOT = resolve(new URL('../../../..', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'));
const argv = process.argv.slice(2);
const flag = name => argv.includes(name);
const opt = (name, fallback) => { const i = argv.indexOf(name); return i >= 0 ? argv[i + 1] : fallback; };
const QUICK = flag('--quick'), UI_ONLY = flag('--ui-only');
const WIDTHS = opt('--widths', '1280,380').split(',').map(Number);
const THEMES = opt('--themes', 'dark,light').split(',');
const WORK = mkdtempSync(join(tmpdir(), 'folio-verify-'));
const OUT = resolve(opt('--out', join(WORK, 'shots')));
const API_PORT = Number(opt('--api-port', 18766)), UI_PORT = Number(opt('--ui-port', 14173));
const summary = { work: WORK, screenshots: OUT, steps: [] };
const isWin = process.platform === 'win32';
let RUN_TESTS = !UI_ONLY && !flag('--serve'), RUN_UI = !QUICK;

function changedFiles() {
  const git = (...a) => spawnSync('git', a, { cwd: ROOT, encoding: 'utf8' });
  const arg = argv[argv.indexOf('--changed') + 1];
  const base = arg && !arg.startsWith('--') ? arg : ['origin/main', 'main'].find(b => git('rev-parse', '--verify', '-q', b).status === 0);
  const mergeBase = base && git('merge-base', base, 'HEAD').stdout.trim();
  const lists = [mergeBase && git('diff', '--name-only', mergeBase, 'HEAD'), git('diff', '--name-only', 'HEAD'), git('ls-files', '--others', '--exclude-standard')];
  return [...new Set(lists.filter(Boolean).flatMap(r => r.stdout.split('\n').filter(Boolean)))];
}
if (flag('--changed')) {
  const files = changedFiles(), scope = classify(files);
  RUN_TESTS = RUN_TESTS && scope.tests; RUN_UI = RUN_UI && scope.ui;
  summary.scope = `${files.length} changed file(s): ${RUN_TESTS ? 'tests + type check' : 'no tests'}, ${RUN_UI ? 'build + UI audit' : 'no UI audit'}`;
  console.log(summary.scope);
}

function step(name, cmd, args, env = {}) {
  const started = Date.now();
  process.stdout.write(`\n== ${name}\n`);
  const r = spawnSync(cmd, args, { cwd: ROOT, env: { ...process.env, ...env }, encoding: 'utf8', shell: isWin, maxBuffer: 64 * 1024 * 1024 });
  const output = `${r.stdout || ''}${r.stderr || ''}`;
  const tail = output.trim().split('\n').slice(-12).join('\n');
  process.stdout.write(tail + '\n');
  const ok = r.status === 0;
  summary.steps.push({ name, ok, seconds: Math.round((Date.now() - started) / 1000), tail: ok ? tail.split('\n').slice(-2).join(' | ') : tail });
  return ok;
}

function python() {
  for (const [cmd, pre] of isWin ? [['py', ['-3']], ['python', []]] : [['python3', []], ['python', []]]) {
    const r = spawnSync(cmd, [...pre, '--version'], { encoding: 'utf8', shell: isWin });
    if (r.status === 0) return [cmd, pre];
  }
  throw new Error('Python 3 not found');
}

function loadPlaywright() {
  const req = createRequire(join(ROOT, 'package.json'));
  const roots = [ROOT, process.env.NODE_PATH, spawnSync('npm', ['root', '-g'], { encoding: 'utf8', shell: isWin }).stdout?.trim()].filter(Boolean);
  for (const base of roots) { try { return req(req.resolve('playwright', { paths: [base] })); } catch { /* next */ } }
  return null;
}

// Serve the fresh build and forward /api to the isolated service.
function serveUi(dist) {
  const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.json': 'application/json', '.webmanifest': 'application/manifest+json' };
  return createServer((req, res) => {
    if (req.url.startsWith('/api/')) {
      const upstream = request({ host: '127.0.0.1', port: API_PORT, path: req.url, method: req.method, headers: req.headers }, r => { res.writeHead(r.statusCode, r.headers); r.pipe(res); });
      upstream.on('error', () => { res.writeHead(502); res.end(); });
      return req.pipe(upstream);
    }
    let file = join(dist, decodeURIComponent(req.url.split('?')[0]));
    if (!existsSync(file) || statSync(file).isDirectory()) file = join(dist, 'index.html');
    res.writeHead(200, { 'Content-Type': types[extname(file)] || 'application/octet-stream' });
    createReadStream(file).pipe(res);
  }).listen(UI_PORT, '127.0.0.1');
}

async function waitFor(url, seconds = 40) {
  for (let i = 0; i < seconds * 2; i++) {
    try { const r = await fetch(url); if (r.ok) return true; } catch { /* retry */ }
    await new Promise(r => setTimeout(r, 500));
  }
  return false;
}

// In-page audit: bright surfaces (dark theme), low-contrast text, sideways overflow.
function pageAudit(theme) {
  const lin = c => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
  const lum = ([r, g, b]) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  const parse = s => { const m = String(s).match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return { rgb: p.slice(0, 3), a: p[3] == null ? 1 : p[3] }; };
  const pageBg = parse(getComputedStyle(document.documentElement).backgroundColor);
  // An opaque gradient (e.g. the dark welcome banner) counts as its average stop color.
  const grad = s => { if (!/gradient\(/.test(s)) return null; const cs = [...String(s).matchAll(/rgba?\([^)]+\)/g)].map(m => parse(m[0]));
    return cs.length && cs.every(c => c.a >= 1) ? { rgb: [0, 1, 2].map(i => cs.reduce((t, c) => t + c.rgb[i], 0) / cs.length), a: 1 } : null; };
  const effBg = el => { const stack = []; for (let e = el; e; e = e.parentElement) { const g = grad(getComputedStyle(e).backgroundImage); if (g) { stack.push(g); break; } const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0) { stack.push(c); if (c.a >= 1) break; } }
    let rgb = pageBg && pageBg.a ? pageBg.rgb : (theme === 'dark' ? [15, 20, 17] : [255, 255, 255]); for (const c of stack.reverse()) rgb = rgb.map((v, i) => v * (1 - c.a) + c.rgb[i] * c.a); return rgb; };
  const desc = e => (e.tagName.toLowerCase() + (typeof e.className === 'string' && e.className ? '.' + e.className.trim().split(/\s+/).slice(0, 2).join('.') : '')).slice(0, 70);
  const bright = new Set(), low = new Set(), wide = new Set(), clipped = new Set(), spill = new Set();
  for (const e of document.querySelectorAll('body *')) {
    const r = e.getBoundingClientRect(); if (r.width < 4 || r.height < 4) continue;
    const cs = getComputedStyle(e); if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) continue;
    const bg = parse(cs.backgroundColor);
    if (theme === 'dark' && bg && bg.a > 0.5 && lum(bg.rgb) > 0.35 && r.width * r.height > 2000) bright.add(desc(e));
    if ([...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && !e.closest('[disabled]')) {
      const fg = parse(cs.color); if (fg) { const b = effBg(e); const L1 = lum(fg.rgb.map((v, i) => v * fg.a + b[i] * (1 - fg.a))), L2 = lum(b);
        const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
        if (ratio < (parseFloat(cs.fontSize) >= 18 ? 3 : 4.5)) low.add(`${desc(e)} ${ratio.toFixed(1)}`); }
    }
    // Informational only (audit.json, never fails the run; also lists clipped table columns): text running past the right edge of the nearest ancestor that clips it (overflow hidden/clip).
    if ([...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) { for (let a = e.parentElement; a && a !== document.body; a = a.parentElement) { if (/hidden|clip/.test(getComputedStyle(a).overflowX)) { const ar = a.getBoundingClientRect(); if (ar.width > 0 && r.right > ar.right + 1) spill.add(`${desc(e)} in ${desc(a)} "${e.textContent.trim().slice(0, 24)}" +${Math.round(r.right - ar.right)}`); break; } } }
    if (r.right > innerWidth + 1) { let clipped = false; for (let a = e.parentElement; a && a !== document.body; a = a.parentElement) if (getComputedStyle(a).overflowX !== 'visible') { clipped = true; break; }
      if (!clipped) wide.add(desc(e)); }
  }
  // Dialog content pushed past the dialog's own left/right edge is clipped (not scrollable): the right-only check above misses the left side.
  for (const d of document.querySelectorAll('[role="dialog"]')) { const dr = d.getBoundingClientRect();
    for (const e of d.querySelectorAll('button, a, input, textarea, h2, h3')) { const r = e.getBoundingClientRect(); if (r.width < 4 || e.closest('[aria-hidden="true"]')) continue;
      let scroller = false; for (let a = e.parentElement; a && a !== d; a = a.parentElement) if (/auto|scroll/.test(getComputedStyle(a).overflowX)) { scroller = true; break; }
      if (!scroller && (r.left < dr.left - 1 || r.right > dr.right + 1)) clipped.add(`${desc(e)} in ${[...(function*() { for (let a = e.parentElement; a && a !== d; a = a.parentElement) if (typeof a.className === 'string' && a.className.trim()) yield a.className.trim().split(/\s+/)[0]; })()].slice(0, 3).join('<')} "${e.textContent.trim().slice(0, 24)}" ${Math.round(r.left - dr.left)}..${Math.round(r.right - dr.right)}`); } }
  return { overflowX: document.documentElement.scrollWidth - innerWidth, bright: [...bright].slice(0, 10), lowContrast: [...low].slice(0, 10), lowCount: low.size, wide: [...wide].slice(0, 5), clipped: [...clipped].slice(0, 8), spill: [...spill].slice(0, 6) };
}

async function uiAudit(playwright) {
  mkdirSync(OUT, { recursive: true });
  const NAV = ['Overview', 'Company', 'Stats', 'Watchlists', 'Portfolio', 'Events', 'Alerts', 'Updates', 'Technicals', 'Analysis', 'News', 'Reports', 'Settings'];
  const SETTINGS_TABS = ['General & alerts', 'Market data', 'News & sources', 'Devices', 'Reports & AI', 'Data & privacy'];
  const browser = await playwright.chromium.launch(existsSync('/opt/pw-browsers/chromium') ? {} : {});
  const results = [];
  for (const theme of THEMES) for (const width of WIDTHS) {
    const ctx = await browser.newContext({ viewport: { width, height: 900 } });
    await ctx.addInitScript(t => localStorage.setItem('folio-theme', t), theme);
    const page = await ctx.newPage(); const errors = [];
    page.on('pageerror', e => errors.push(String(e).slice(0, 200)));
    await page.goto(`http://127.0.0.1:${UI_PORT}/`, { waitUntil: 'networkidle' }); await page.waitForTimeout(1200);
    const shoot = async name => {
      await page.waitForTimeout(600);
      await page.screenshot({ path: join(OUT, `${theme}-${width}-${name}.png`), fullPage: true });
      const r = await page.evaluate(pageAudit, theme);
      results.push({ theme, width, screen: name, ...r });
    };
    const openMenu = async () => { if (width < 760) { const m = page.locator('.mobile-menu').first(); if (await m.isVisible().catch(() => false)) { await m.click(); await page.waitForTimeout(250); } } };
    const missing = what => results.push({ theme, width, screen: 'missing', errors: [`${what} not found`] });
    for (const name of NAV) {
      await openMenu();
      const btn = name === 'Settings' ? page.locator('.settings-nav').first() : page.locator('nav button', { hasText: new RegExp('^' + name) }).first();
      // Updates sits under the collapsed "More tools" group.
      if (!(await btn.isVisible().catch(() => false))) await page.locator('.sidebar-disclosure > summary').first().click({ timeout: 2000 }).catch(() => {});
      if (!(await btn.count())) continue;
      await btn.click({ timeout: 4000 }).catch(() => {});
      await page.waitForLoadState('networkidle').catch(() => {});
      await shoot(name.toLowerCase());
      // The default Alerts filter shows few rows and Reports opens on the schedule: also audit the populated inbox and the library / documents tabs.
      if (name === 'Overview' && !flag('--no-sample') && !(await page.locator('.r4-movers button').count())) missing('Overview Groups today: best/worst tickers as buttons that open the company');
      if (name === 'Technicals' && !(await page.getByRole('button', { name: 'Export readings CSV' }).count())) missing('Technicals Export readings CSV button');
      if (name === 'Technicals' && !(await page.locator('th button.sort-head', { hasText: 'RSI' }).count())) missing('Technicals RSI column header as a sort button');
      if (name === 'Alerts' && !flag('--no-sample') && !(await page.getByRole('button', { name: /unread outside Key developments/ }).count())) missing('Alerts hint about unread alerts outside Key developments (test data has unread price alerts)');
      if (name === 'Alerts' && !(await page.getByLabel('How long to mute a company').count())) missing('Alerts by company: mute duration choice');
      if (name === 'Alerts' && !(await page.getByRole('heading', { name: 'Rules that fired' }).count())) missing('Alerts: Rules that fired panel');
      if (name === 'Technicals' && !(await page.getByRole('heading', { name: 'Volume vs 20-session average' }).count())) missing('Technicals: Volume vs 20-session average panel');
      if (name === 'Technicals' && !(await page.getByRole('heading', { name: 'Deepest falls in the last year' }).count())) missing('Technicals: Deepest falls in the last year panel');
      for (const h of ['Opening gaps', 'Biggest single-session moves', 'Unusually wide sessions', 'How jumpy each company is now', 'New highs and lows', 'Watchlist breadth']) if (name === 'Technicals' && !(await page.getByRole('heading', { name: h }).count())) missing(`Technicals: ${h} panel`);
      if (name === 'Portfolio' && !flag('--no-sample') && !(await page.getByRole('heading', { name: 'Month by month' }).count())) missing('Portfolio: Month by month panel');
      if (name === 'Portfolio' && !flag('--no-sample') && !(await page.getByRole('heading', { name: 'How your holdings move with SPY' }).count())) missing('Portfolio: How your holdings move with SPY panel');
      if (name === 'Portfolio' && !flag('--no-sample') && !(await page.getByRole('heading', { name: "Your holdings' biggest days" }).count())) missing("Portfolio: Your holdings' biggest days panel");
      if (name === 'Portfolio' && !flag('--no-sample') && !(await page.getByRole('heading', { name: 'Up and down sessions by holding' }).count())) missing('Portfolio: Up and down sessions by holding panel');
      if (name === 'Portfolio' && !flag('--no-sample') && !(await page.getByRole('heading', { name: 'What moved your portfolio today' }).count())) missing('Portfolio: What moved your portfolio today panel');
      if (name === 'Portfolio' && !flag('--no-sample') && !(await page.getByRole('heading', { name: 'Your holdings vs SPY' }).count())) missing('Portfolio: Your holdings vs SPY panel');
      if (name === 'Portfolio' && !flag('--no-sample') && !(await page.getByText('Each holding over the same dates').count())) missing('Portfolio: each holding vs SPY table');
      if (name === 'Alerts' && !flag('--no-sample') && !(await page.getByRole('button', { name: /^Mute / }).count())) missing('Alerts by company: a Mute button per company');
      if (name === 'Alerts') { const all = page.locator('select:has(option[value="all"])').first(); if (await all.count()) { await all.selectOption('all').catch(() => {}); await shoot('alerts-all'); } else missing('Alerts filter "All alerts"'); }
      if (name === 'Alerts') { const edit = page.locator('.rule-edit-open').first(); if (await edit.count()) { await edit.click(); await shoot('rule-edit'); await page.keyboard.press('Escape'); } else if (!flag('--no-sample')) missing('Alert rule "Edit" button'); }
      if (name === 'Reports') for (const tab of ['Report library', 'Documents & diary']) {
        const t = page.locator('[role="tab"]', { hasText: tab }).first();
        if (!(await t.count())) { missing(`Reports tab "${tab}"`); continue; }
        await t.click({ timeout: 4000 }).catch(() => {}); await page.waitForLoadState('networkidle').catch(() => {}); await shoot('reports-' + tab.toLowerCase().replace(/\W+/g, '-'));
        if (tab === 'Documents & diary' && !flag('--no-sample') && !(await page.getByRole('link', { name: 'Open original source' }).count())) missing('Saved documents "Open original source" link');
      }
    }
    // The NAV loop ends on Settings: audit every sub-tab; a missing one is a problem, not a skip.
    for (const tab of SETTINGS_TABS) {
      const t = page.locator('.settings-tabs [role="tab"]', { hasText: tab }).first();
      if (!(await t.count())) { missing(`Settings tab "${tab}"`); continue; }
      await t.click({ timeout: 4000 }).catch(() => {}); await page.waitForLoadState('networkidle').catch(() => {});
      if (tab === 'Data & privacy') { // "Back up now" writes into the throwaway data dir only
        if (!(await page.getByRole('button', { name: 'Save to file' }).count())) missing('Settings "Save to file" (browser data backup)');
        const b = page.getByRole('button', { name: 'Back up now' });
        if (!(await b.count())) missing('Settings "Back up now" button');
        else { await b.click(); await page.getByText('Backup saved.').waitFor({ timeout: 6000 }).catch(() => missing('"Back up now" did not report "Backup saved."')); }
      }
      if (tab === 'News & sources') { // removing a feed offers Undo, which must bring the same feed back (throwaway data dir)
        const rm = page.getByRole('button', { name: /^Remove / }).first();
        if (await rm.count()) {
          const label = ((await rm.getAttribute('aria-label')) || '').replace(/^Remove /, '');
          await rm.click();
          const undo = page.getByRole('button', { name: 'Undo' });
          await undo.waitFor({ timeout: 6000 }).catch(() => missing('Removing a feed did not offer Undo'));
          if (await undo.count()) { await undo.click(); await page.getByRole('button', { name: `Remove ${label}` }).waitFor({ timeout: 6000 }).catch(() => missing(`Undo did not bring back the feed "${label}"`)); }
        } else missing('Settings feed list has no Remove button to test Undo with');
      }
      await shoot('settings-' + tab.toLowerCase().replace(/\W+/g, '-'));
    }
    await openMenu(); await page.locator('nav button', { hasText: /^Overview/ }).first().click().catch(() => {});
    const heat = page.locator('summary', { hasText: 'Watchlist heatmap' }).first();
    if (await heat.count()) { await heat.click(); await shoot('heatmap'); await heat.click(); }
    const company = page.locator('.company-button').first();
    if (await company.count()) { await company.click(); await page.waitForTimeout(1500); await shoot('company-chart'); await page.keyboard.press('Escape'); }
    // The company detail modal for the seeded TEST holding, from the Portfolio table; the tall viewport shows its whole scrolling body.
    await openMenu(); await page.locator('nav button', { hasText: /^Portfolio/ }).first().click().catch(() => {});
    const holding = page.locator('.company-button', { hasText: 'ZZTEST1' }).first();
    if (!(await holding.count())) { if (!flag('--no-sample')) missing('Company button for ZZTEST1'); }
    else {
      await holding.click(); await page.locator('[role="dialog"]').first().waitFor({ timeout: 4000 }).catch(() => {}); await page.waitForLoadState('networkidle').catch(() => {}); await page.waitForTimeout(1500);
      await page.setViewportSize({ width, height: 2600 }); await shoot('company-modal'); await page.setViewportSize({ width, height: 900 });
      await page.keyboard.press('Escape'); await page.waitForTimeout(300);
      if (await page.locator('[role="dialog"]').count()) missing('Company modal did not close on Escape');
    }
    // Pinned companies lead Ctrl-K when nothing is typed, and the shortcut list shows the News keys. Needs a reload to read the pin.
    await page.evaluate(() => localStorage.setItem('folio-pinned-symbols-v1', JSON.stringify(['ZZTEST2']))); await page.reload({ waitUntil: 'networkidle' }); await page.waitForTimeout(1200);
    await page.keyboard.press('?'); await page.waitForTimeout(400);
    if (!(await page.getByText('Mark read or unread').count())) missing('Keyboard help does not list the News keys');
    await shoot('shortcuts'); await page.keyboard.press('Escape'); await page.waitForTimeout(200);
    const qs = page.locator('.quick-search-button').first();
    if (!(await qs.isVisible().catch(() => false))) missing('Quick search button');
    else {
      await qs.click(); await shoot('quick-search');
      if (!(await page.getByText('Pinned · ').count()) && !flag('--no-sample')) missing('Quick search does not offer the pinned company first');
      const all = page.locator('[role="tab"]', { hasText: /^Everything$/ }).first();
      if (await all.count()) { await all.click(); await page.waitForLoadState('networkidle').catch(() => {}); await shoot('quick-search-everything'); }
      else missing('Quick search "Everything" tab');
      await page.keyboard.press('Escape');
    }
    await page.goto(`http://127.0.0.1:${UI_PORT}/?view=screen`, { waitUntil: 'networkidle' }); await page.waitForTimeout(1200);
    await shoot('market-screen');
    if (!flag('--no-sample') && !(await page.getByText(/older price and (is|are) not ranked/).count())) missing('Market screen note about names with an older price (ZZTEST3 stops 4 sessions early)');
    // Pinned tickers and the More menu open: the phone-width overflow and off-screen menu regressions only show with them open.
    const pinned = page.locator('.ms-pinned > summary').first();
    if (!(await pinned.count())) missing('Market screen "Pinned tickers"');
    else { await pinned.click(); await shoot('market-screen-pinned'); await pinned.click(); }
    const more = page.locator('.ms-more > summary').first();
    if (!(await more.count())) missing('Market screen "More" menu');
    else {
      await more.click(); await shoot('market-screen-more'); await page.keyboard.press('Escape'); await page.waitForTimeout(200);
      if (await page.locator('.ms-more[open]').count()) missing('Market screen More menu did not close on Escape');
    }
    await page.evaluate(() => localStorage.removeItem('folio-pinned-symbols-v1'));
    // Real round trip of "Save to file" / "Restore from file" for browser-only data. Last in the pass: the restore reloads the app.
    await page.goto(`http://127.0.0.1:${UI_PORT}/`, { waitUntil: 'networkidle' }); await page.waitForTimeout(1200);
    await openMenu(); await page.locator('.settings-nav').first().click().catch(() => {});
    await page.locator('.settings-tabs [role="tab"]', { hasText: 'Data & privacy' }).first().click({ timeout: 4000 }).catch(() => {});
    if (await page.getByRole('button', { name: 'Save to file' }).count()) {
          await page.evaluate(() => localStorage.setItem('folio-pinned-symbols-v1', JSON.stringify(['ZZTEST1'])));
          const [download] = await Promise.all([page.waitForEvent('download', { timeout: 5000 }).catch(() => null), page.getByRole('button', { name: 'Save to file' }).click()]);
          if (!download) missing('"Save to file" did not download a file');
          else {
            const saved = await download.path();
            await page.evaluate(() => localStorage.removeItem('folio-pinned-symbols-v1'));
            page.once('dialog', d => void d.accept());
            const loaded = page.waitForEvent('load', { timeout: 8000 }).catch(() => null);
            await page.locator('input[type="file"][aria-label="Choose a browser data file"]').setInputFiles(saved);
            await loaded; await page.waitForLoadState('networkidle').catch(() => {}); await page.waitForTimeout(2000); // let the reloaded app finish drawing before the next screens
            const back = await page.evaluate(() => localStorage.getItem('folio-pinned-symbols-v1'));
            if (back !== JSON.stringify(['ZZTEST1'])) missing(`Browser data restore did not bring the pin back (got ${back})`);
            await page.evaluate(() => localStorage.removeItem('folio-pinned-symbols-v1'));
          }
    } else missing('Settings "Save to file" for the round trip');
    if (errors.length) results.push({ theme, width, screen: 'page-errors', errors });
    await ctx.close();
  }
  await browser.close();
  return results;
}

// TEST data for the audit only, so portfolio panels are seen with data. Writes only inside WORK (a temp dir).
async function seedSample(dataDir) {
  const tmp = resolve(tmpdir()) + sep;
  if (!resolve(dataDir).startsWith(tmp) || !resolve(dataDir).startsWith(WORK + sep)) throw new Error(`refusing to seed outside the temp dir: ${dataDir}`);
  const api = `http://127.0.0.1:${API_PORT}/api`;
  const post = async (path, body, token) => { const r = await fetch(api + path, { method: 'POST', headers: { 'Content-Type': 'application/json', ...(token && { Authorization: `Bearer ${token}` }) }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`); return r.json(); };
  const { token } = await post('/local-session', {});
  const tickers = [['ZZTEST1', 40, 25], ['ZZTEST2', 120, 8], ['ZZTEST3', 15, 100]];
  const days = []; for (let d = new Date(); days.length < 260; d.setUTCDate(d.getUTCDate() - 1)) if (d.getUTCDay() % 6) days.unshift(d.toISOString().slice(0, 10));
  const bars = {};
  for (const [i, [symbol, base, quantity]] of tickers.entries()) {
    await post('/instruments', { symbol, name: `Test company ${i + 1} (sample data)`, groups: ['Sample (test data)'], status: 'watching', verified: true }, token);
    await post('/positions', { symbol, quantity, avg_cost: base }, token);
    // Deterministic pattern: a gentle trend (up, flat, down) plus a sine wave.
    // ZZTEST3 stops 4 sessions early, so the audit also shows the "price from an earlier session" flag.
    bars[symbol] = days.slice(0, i === 2 ? -4 : undefined).map((date, n) => { const close = +(base * (1 + (1 - i) * 0.1 * n / 260 + 0.06 * Math.sin(n / (9 + 4 * i)))).toFixed(2);
      return { date, open: close, high: +(close * 1.01).toFixed(2), low: +(close * 0.99).toFixed(2), close, volume: 100000 + 1000 * n }; });
  }
  // SPY closes for the "Your holdings vs SPY" panel and its per-holding table: the same labelled test pattern, stored with the sample source, temp dir only.
  bars.SPY = days.map((date, n) => { const close = +(500 * (1 + 0.04 * n / 260 + 0.03 * Math.sin(n / 11))).toFixed(2);
    return { date, open: close, high: +(close * 1.01).toFixed(2), low: +(close * 0.99).toFixed(2), close, volume: 1000000 }; });
  // One future dated event so the Events and At-a-glance panels show a populated state (labelled test data; source reads "Manually confirmed").
  await post('/events', { symbol: 'ZZTEST1', title: 'Sample event (test data)', url: 'https://example.com/sample-event', occurs_at: new Date(Date.now() + 9 * 864e5).toISOString() }, token);
  // A test feed, so the Settings audit can remove it and press Undo.
  await post('/feeds', { symbol: 'ZZTEST1', url: 'https://example.com/sample-test/feed.xml', label: 'Sample feed (test data)' }, token);
  const [py, pre] = python();
  const r = spawnSync(py, [...pre, '-c', "import json,sys\nfrom backend.store import Store\ns=Store(sys.argv[1])\nfor k,v in json.load(sys.stdin).items():s.put_bars(k,v,source='sample (test data)')", join(dataDir, 'folio.sqlite3')],
    { cwd: ROOT, input: JSON.stringify(bars), encoding: 'utf8' });
  if (r.status !== 0) throw new Error(`bars: ${r.stderr}`);
  return `${tickers.length} TEST instruments/positions, ${days.length} daily bars each, 1 future TEST event; ${await seedPopulated(post, token, py, pre, dataDir)}`;
}

// Populated-panel TEST data: sold ticker ZZTEST4, rules, saved headlines/filings, saved alerts, notes, documents. Every title says
// "(test data)", source 'sample (test data)', URLs under https://example.com/sample-test/. Times are fixed offsets from today 00:00 UTC.
async function seedPopulated(post, token, py, pre, dataDir) {
  const T = '(test data)', U = 'https://example.com/sample-test/', base = Date.UTC(new Date().getUTCFullYear(), new Date().getUTCMonth(), new Date().getUTCDate());
  const ago = h => new Date(base - h * 36e5).toISOString();
  await post('/instruments', { symbol: 'ZZTEST4', name: `Test company 4 sold ${T}`, groups: ['Sample (test data)'], status: 'sold', verified: true }, token);
  const rules = [['company', 'symbol', 'ZZTEST1'], ['filing', 'symbol', 'ZZTEST1'], ['earnings', 'all', ''], ['company', 'symbol', 'ZZTEST4'],
    ['rsi_below', 'symbol', 'ZZTEST2', 30], ['price_above', 'group', 'Sample (test data)', 100], ['drawdown', 'symbol', 'ZZTEST3', -10]];
  for (const [kind, target_type, target, threshold] of rules) { try { await post('/rules', { kind, target_type, target, threshold, enabled: true }, token); } catch (error) { if (!/already have/.test(String(error.message || error))) throw error; } } // a built-in default may already be the same rule
  const long150 = `ZZTEST1: Sample headline long enough to wrap over several lines on a phone screen ${T} `.padEnd(150, 'and keep going ').slice(0, 150);
  const noSpace60 = '(test-data)'.padEnd(60, 'Unbroken').slice(0, 60), noSpace60Named = 'ZZTEST1:(test-data)'.padEnd(60, 'Unbroken').slice(0, 60); // the second names the ticker so the company window lists it
  const rest = [`Sample quarterly results announced ${T}`, `Sample product update ${T}`, `Sample filing: annual report ${T}`, `Sample leadership change ${T}`,
    `Sample partnership news ${T}`, `Sample guidance revised ${T}`, `Sample dividend declared ${T}`, `Sample analyst day scheduled ${T}`, `Sample supply update ${T}`, `Sample regulatory note ${T}`];
  const syms = ['ZZTEST1', 'ZZTEST1', 'ZZTEST2', 'ZZTEST3', 'ZZTEST1', 'ZZTEST2'], kinds = ['news', 'news', 'company', 'news', 'filing', 'company'];
  // Headlines name the ticker (company window "Recent company news" only lists explicit mentions); every fourth one names it only in the excerpt.
  const titles = [long150, noSpace60, ...rest.map((t, i) => i % 4 === 1 ? t : `${syms[(i + 2) % 6]}: ${t}`), noSpace60Named];
  const events = titles.map((title, i) => ({ id: `sample-test-ev-${i + 1}`, symbol: syms[i % 6], kind: kinds[i % 6], title, url: `${U}event-${i + 1}`, published_at: ago(3 + i * 7), occurs_at: null,
    source: 'sample (test data)', summary: `${syms[i % 6]} sample summary ${T}. ${'This is deterministic placeholder text used to check wrapping in lists and windows. '.repeat(i % 3 + 1)}` }));
  const kindFor = e => e.kind === 'filing' ? 'filing' : 'company';
  const alerts = events.slice(0, 9).map((e, i) => ({ id: `sample-test-al-${i + 1}`, event_id: e.id, symbol: e.symbol, kind: kindFor(e), title: e.title, body: e.summary, url: e.url, created_at: ago(2 + i * 6), read_at: i % 3 === 2 ? ago(1 + i * 6) : null }));
  alerts.push(
    { id: 'sample-test-al-10', event_id: null, symbol: 'ZZTEST2', kind: 'rsi_below', title: `RSI below 30 ${T}`, body: `Sample technical alert ${T}`, url: '', created_at: ago(20), read_at: null },
    { id: 'sample-test-al-11', event_id: null, symbol: 'ZZTEST3', kind: 'price_above', title: `Price above 100 ${T}`, body: `Sample price alert ${T}`, url: '', created_at: ago(30), read_at: ago(29) },
    { id: 'sample-test-al-12', event_id: null, symbol: 'MACRO', kind: 'macro', title: `Sample macro calendar reminder ${T}`, body: `Sample reminder ${T}`, url: `${U}macro`, created_at: ago(40), read_at: null });
  const code = "import json,sys\nfrom backend.store import Store\ns=Store(sys.argv[1]);d=json.load(sys.stdin)\nfor e in d['events']:s.ingest_event(e,notify=False)\n" +
    "with s.db() as c:\n for a in d['alerts']:c.execute('INSERT OR IGNORE INTO alerts VALUES(?,?,?,?,?,?,?,?,?,?)',(a['id'],a['event_id'],a['symbol'],a['kind'],a['title'],a['body'],a['url'],a['created_at'],a['read_at'],None))";
  const r = spawnSync(py, [...pre, '-c', code, join(dataDir, 'folio.sqlite3')], { cwd: ROOT, input: JSON.stringify({ events, alerts }), encoding: 'utf8' });
  if (r.status !== 0) throw new Error(`events/alerts: ${r.stderr}`);
  const note = `Sample note ${T}: ${'placeholder text for a long saved note that has to wrap inside the narrow company window. '.repeat(4)}`;
  await post('/notes', { symbol: 'ZZTEST1', note, tags: ['sample', 'test data'] }, token);
  await post('/notes', { symbol: 'ZZTEST2', note: `Short sample note ${T}`, tags: ['sample'] }, token);
  await post('/research/document', { title: `Sample saved document ${T}`, symbol: 'ZZTEST1', url: `${U}document`, text: `Sample document text ${T}. Placeholder content only.` }, token);
  await post('/research/document', { title: long150, symbol: 'ZZTEST2', url: `${U}document-long`, text: `Second sample document ${T}. Placeholder content only.` }, token);
  await post('/research/diary', { symbol: 'ZZTEST1', body: `Sample diary entry ${T}. Placeholder thesis text.` }, token);
  return `sold TEST ticker, ${rules.length} rules, ${events.length} saved headlines/filings, ${alerts.length} saved alerts, 2 notes, 2 documents, 1 diary entry`;
}

const children = [];
let server;
const cleanup = () => { for (const c of children) { try { isWin ? spawnSync('taskkill', ['/pid', String(c.pid), '/T', '/F']) : process.kill(-c.pid); } catch { try { c.kill(); } catch { /* gone */ } } } server?.close(); };
process.on('exit', cleanup); process.on('SIGINT', () => process.exit(130));

let ok = true;
if (RUN_TESTS) {
  const [py, pre] = python();
  ok = step('Python tests', py, [...pre, '-m', 'pytest', 'tests', '-q', '-p', 'no:cacheprovider']) && ok;
  const nodeTests = spawnSync(isWin ? 'cmd' : 'sh', isWin ? ['/c', 'dir /b tests\\*.test.mjs'] : ['-c', 'ls tests/*.test.mjs'], { cwd: ROOT, encoding: 'utf8' })
    .stdout.trim().split(/\r?\n/).map(f => (isWin ? join('tests', f) : f));
  ok = step('Frontend tests (TZ=America/New_York)', process.execPath, ['--experimental-strip-types', '--test', ...nodeTests], { TZ: 'America/New_York' }) && ok;
  ok = step('Type check', 'npx', ['tsc', '-b']) && ok;
}
if (RUN_UI) {
  const dist = join(WORK, 'dist');
  const built = step('Production build', 'npx', ['vite', 'build', '--outDir', dist, '--emptyOutDir']);
  ok = built && ok;
  const playwright = built && loadPlaywright();
  if (!playwright) {
    summary.steps.push({ name: 'UI audit', ok: false, blocked: built, tail: built ? 'Playwright not found: run `npm i -D playwright && npx playwright install chromium`, or use the Playwright MCP plugin.' : 'Skipped: build failed.' });
    ok = false;
  } else {
    const [py, pre] = python();
    const svc = spawn(py, [...pre, '-m', 'backend.server', '--port', String(API_PORT), '--data-dir', join(WORK, 'data'), '--no-network'],
      { cwd: ROOT, stdio: 'ignore', detached: !isWin, shell: isWin });
    children.push(svc);
    server = serveUi(dist);
    if (!(await waitFor(`http://127.0.0.1:${UI_PORT}/api/health`))) {
      summary.steps.push({ name: 'UI audit', ok: false, blocked: true, tail: `Isolated service did not start on port ${API_PORT} (is the port in use?)` }); ok = false;
    } else {
      if (!flag('--no-sample')) {
        const seeded = await seedSample(join(WORK, 'data')).then(t => ({ ok: true, tail: t }), e => ({ ok: false, tail: String(e.message || e).slice(0, 300) }));
        summary.steps.push({ name: 'Seed TEST sample data', ...seeded }); ok = seeded.ok && ok; console.log(`\n== Seed TEST sample data\n${seeded.tail}`);
      }
      if (flag('--serve')) {
        console.log(`\nServing Folio with TEST data at http://127.0.0.1:${UI_PORT}/ (service on ${API_PORT}, temp data ${join(WORK, 'data')}). Ctrl+C stops it.`);
        await new Promise(() => {});
      }
      const results = await uiAudit(playwright);
      const problems = results.filter(r => r.errors || r.overflowX > 0 || r.bright?.length || r.clipped?.length);
      const contrast = results.filter(r => r.lowCount).map(r => `${r.theme}@${r.width} ${r.screen}: ${r.lowCount}`);
      writeFileSync(join(OUT, 'audit.json'), JSON.stringify(results, null, 1));
      summary.steps.push({ name: 'UI audit', ok: problems.length === 0, screens: results.length,
        problems: problems.map(r => ({ at: `${r.theme}@${r.width} ${r.screen}`, overflowX: r.overflowX, bright: r.bright, wide: r.wide, clipped: r.clipped, errors: r.errors })),
        lowContrastByScreen: contrast });
      ok = ok && problems.length === 0;
    }
  }
}
if (!RUN_TESTS && !RUN_UI) console.log('Nothing to verify for these changes.');
summary.ok = ok;
mkdirSync(OUT, { recursive: true });
const markdown = renderMarkdown(summary);
writeFileSync(join(OUT, 'summary.json'), JSON.stringify(summary, null, 1));
writeFileSync(join(OUT, 'summary.md'), markdown);
if (opt('--summary', '')) writeFileSync(resolve(opt('--summary', '')), markdown);
else if (process.env.GITHUB_STEP_SUMMARY) appendFileSync(process.env.GITHUB_STEP_SUMMARY, markdown);
console.log('\n' + JSON.stringify(summary, null, 1));
console.log(`Artifacts (screenshots, audit.json, summary.md/json): ${OUT}`);
cleanup();
// The service may still be writing: wait for it to exit, and never fail a passing run over a temp folder.
await Promise.all(children.map(c => c.exitCode ?? c.signalCode ?? new Promise(done => { c.once('exit', done); setTimeout(done, 10000).unref(); })));
if (ok && !argv.includes('--keep')) try { rmSync(join(WORK, 'data'), { recursive: true, force: true, maxRetries: 10, retryDelay: 300 }); } catch (e) { console.warn(`Temp data left in ${WORK}: ${e.code}`); }
// 1 = something failed, 2 = only the UI audit could not run.
process.exit(ok ? 0 : summary.steps.some(x => !x.ok && !x.blocked) ? 1 : 2);
