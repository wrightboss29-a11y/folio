// Pure helpers for verify.mjs (kept apart so tests/verify_script.test.mjs can import them).

// Which checks does a set of changed files need? Paths are repo-relative with "/" separators.
export function classify(files) {
  const any = re => files.some(f => re.test(f));
  const python = any(/^(backend\/|requirements\.txt$|tests\/.*\.py$|scripts\/.*\.py$)/);
  const frontend = any(/^(src\/.*\.(tsx?|jsx?|mjs|css)$|tests\/.*\.mjs$|scripts\/.*\.mjs$|\.claude\/(hooks\/|skills\/|settings\.json$)|claude-desktop\/.*\.mjs$|package\.json$|pnpm-lock\.yaml$|tsconfig.*\.json$|vite\.config\.ts$)/);
  const ui = any(/^(src\/|public\/|index\.html$|vite\.config\.ts$|scripts\/dark-theme\.mjs$|package\.json$|pnpm-lock\.yaml$)/);
  return { python, frontend, ui, tests: python || frontend, nothing: !python && !frontend && !ui };
}

// Markdown for a CI job summary (GITHUB_STEP_SUMMARY) or a PR comment.
export function renderMarkdown(summary) {
  const rows = summary.steps.map(s => `| ${s.name} | ${s.ok ? 'pass' : 'FAIL'} | ${s.seconds ?? ''} |`);
  const out = [`## Folio verification: ${summary.ok ? 'passed' : 'FAILED'}`, '', '| Step | Result | Seconds |', '|---|---|---|', ...rows];
  for (const s of summary.steps.filter(s => !s.ok && s.tail)) out.push('', `**${s.name}**`, '```', String(s.tail).trim(), '```');
  const ui = summary.steps.find(s => s.problems);
  if (ui?.problems?.length) {
    out.push('', '**UI problems**');
    for (const p of ui.problems) out.push(`- ${p.at}: ${[p.overflowX > 0 && `sideways overflow ${p.overflowX}px`, p.bright?.length && `bright surfaces ${p.bright.join(', ')}`, p.clipped?.length && `dialog content clipped at its edge ${p.clipped.join(', ')}`, p.errors?.length && `page errors ${p.errors.join('; ')}`].filter(Boolean).join('; ')}`);
  }
  if (ui?.lowContrastByScreen?.length) out.push('', `Low-contrast text counts (compare with the previous run): ${ui.lowContrastByScreen.join(', ')}`);
  if (summary.scope) out.push('', `Scope: ${summary.scope}`);
  return out.join('\n') + '\n';
}
