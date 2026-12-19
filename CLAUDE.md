@AGENTS.md

## Claude Code specifics

- Hooks in `.claude/settings.json` block edits to runtime data and flag whole-file
  line-ending rewrites and Python syntax errors. If a hook blocks you, change approach;
  do not work around it.
- `/verify-folio` runs tests, build and the 1280/380 UI audit. Use it before reporting
  that a change works.
- `/desktop-release` builds the Claude desktop-app bundle; publishing needs Wright's OK.
- Reviewers: `data-integrity-reviewer` (prices, schema, user data, advice wording) and
  `ui-theme-reviewer` (dark theme, contrast, 380px layout). Run them on non-trivial diffs.
- context7 (in `.mcp.json`) has current React 19, Vite 6 and Tauri 2 docs.

## Working with several agents

- `/team <job>` splits a large job into non-overlapping areas, runs one `implementer` agent per
  area in parallel (each in its own git worktree), merges the branches and verifies. Subagents
  inherit the model you are using; nothing is pinned.
- Rules for every agent: own your files and edit only those; add new files rather than editing the
  huge one-line stylesheets (`src/style.css`, `src/ui-simplify.css`) and `src/App.tsx`; keep line
  endings; commit on your branch; do not push; report real, verified items only.
- The advisor (a second opinion on hard design calls, used sparingly) is Sonnet 5.5, set in
  `.claude/settings.json` (`advisorModel`). To use Opus again set it to `claude-opus-5-5`.
- Save usage: run tests, builds and the UI audit once after a batch of work, not after each item.
