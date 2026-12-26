import test from 'node:test';
import assert from 'node:assert/strict';
import { classify, renderMarkdown } from '../.claude/skills/verify-folio/scripts/lib.mjs';
import { pinnedProblems } from '../scripts/check-line-endings.mjs';

test('classify picks Python, frontend and UI checks from changed paths', () => {
  assert.deepEqual(classify(['backend/store.py']), { python: true, frontend: false, ui: false, tests: true, nothing: false });
  assert.equal(classify(['tests/test_research.py']).python, true);
  const css = classify(['src/news-desk.css']);
  assert.deepEqual([css.ui, css.frontend, css.python], [true, true, false]);  // some frontend tests read stylesheets
  assert.equal(classify(['.claude/settings.json']).frontend, true);  // tests/hooks.test.mjs reads it
  const tsx = classify(['src/App.tsx']);
  assert.deepEqual([tsx.ui, tsx.frontend, tsx.tests], [true, true, true]);
  assert.equal(classify(['tests/hooks.test.mjs']).frontend, true);
  assert.equal(classify(['.claude/hooks/protect-data.mjs']).frontend, true);
  assert.equal(classify(['scripts/dark-theme.mjs']).ui, true);
  assert.equal(classify(['pnpm-lock.yaml']).ui, true);
});

test('docs, CI and launcher-only changes verify nothing', () => {
  for (const f of ['README.md', 'docs/ARCHITECTURE.md', 'STATUS.md', '.github/workflows/checks.yml', 'scripts/Open-Folio-Windows.cmd', 'claude-desktop/README.md'])
    assert.equal(classify([f]).nothing, true, f);
  assert.equal(classify([]).nothing, true);
  assert.equal(classify(['README.md', 'backend/server.py']).nothing, false);
});

test('renderMarkdown lists steps, failure tails and UI problems', () => {
  const md = renderMarkdown({ ok: false, scope: '3 changed file(s)', steps: [
    { name: 'Python tests', ok: true, seconds: 40 },
    { name: 'Type check', ok: false, seconds: 5, tail: 'src/App.tsx(1,1): error TS2304' },
    { name: 'UI audit', ok: false, problems: [{ at: 'dark@380 news', overflowX: 12, bright: ['div.panel'] }], lowContrastByScreen: ['light@1280 news: 4'] },
  ] });
  assert.match(md, /Folio verification: FAILED/);
  assert.match(md, /\| Python tests \| pass \| 40 \|/);
  assert.match(md, /\| Type check \| FAIL \| 5 \|/);
  assert.match(md, /error TS2304/);
  assert.match(md, /dark@380 news: sideways overflow 12px; bright surfaces div\.panel/);
  assert.match(md, /Scope: 3 changed file/);
  assert.match(renderMarkdown({ ok: true, steps: [] }), /passed/);
});

test('pinnedProblems flags only pinned files stored with CRLF or mixed endings', () => {
  const listing = [
    'i/lf    w/lf    attr/text eol=crlf    \tscripts/ok.cmd',
    'i/mixed w/mixed attr/text eol=crlf    \tscripts/Open Folio.cmd',
    'i/crlf  w/crlf  attr/text eol=lf      \tscripts/x.sh',
    'i/mixed w/mixed attr/                 \tsrc/App.tsx',
    'i/none  w/none  attr/text eol=lf      \tscripts/empty.sh',
  ].join('\n');
  const problems = pinnedProblems(listing);
  assert.equal(problems.length, 2);
  assert.match(problems[0], /scripts\/Open Folio\.cmd: stored with mixed/);
  assert.match(problems[1], /scripts\/x\.sh: stored with crlf/);
});
