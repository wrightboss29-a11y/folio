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
