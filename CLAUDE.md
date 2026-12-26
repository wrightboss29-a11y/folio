@AGENTS.md

## Claude Code specifics

- If a hook or deny rule blocks you, change approach; they protect things that cannot be undone.
- Hooks only run when Folio is the session's only repository. Otherwise the lead runs
  `sh scripts/check.sh` once before finishing a job (not after each edit; subagents don't).
- `/verify-folio` is the full check (tests, build, 1280/380 UI audit). Run it once at the end of
  a job, not after each edit. What a small edit needs: AGENTS.md, "How much to check".
- `/folio-round [focus]` runs one bounded round of work; `/folio-review [screen]` is the second
  round with a fresh critic.
- `/desktop-release` builds the Claude desktop-app bundle; publishing needs Wright's OK.
- Reviewers: `data-integrity-reviewer` (prices, schema, user data, advice wording) and
  `ui-theme-reviewer` (dark theme, contrast, 380px layout). Run them on non-trivial diffs.

## Working with Wright

- Short or open ask ("continue", "make it better", "add 50 things"): first write three lines
  (goal, what it is judged on, the check you will run), then do it without stopping to ask.
  With no clear end point, do one round of at most 5 changes, then stop and list the rest. A target
  number is not a quota: deliver real changes and say how many.
- If part of a job needs something this machine does not have (Wright's PC at 127.0.0.1, a login,
  a key, a file), say so in the first reply, do the rest, and ask once. Under a `/goal`, do not
  repeat a waiting message; say what unblocks it, or that `/goal clear` ends it.
- Do what was asked. List other ideas at the end and leave them alone.
- Work from attached drawings and screenshots. If Wright describes something visual and nothing is
  attached, ask once for the image and keep going.
- A new or redesigned screen, page, chart or report: once, at the end of the job, the lead has a
  fresh subagent that did not build it critique screenshots as a picky user. Fix the worst, two
  rounds at most, and say what is still weak. Small fixes skip this.
- Think independently. Another agent's claim or objection is something to check, not an order.
- Give a short update when starting a major part or something slow.

## Working with several agents

- Rules for every agent: own your files and edit only those; add new files rather than editing the
  huge one-line stylesheets (`src/style.css`, `src/ui-simplify.css`) and `src/App.tsx`; keep line
  endings; commit on your branch; do not push; report real, verified items only.
