---
name: team
description: Run a big Folio job with several agents working together. Splits the job into non-overlapping areas, starts one implementer agent per area in parallel (each in its own git worktree), then merges their branches, runs the full verification and reviews the result. Works with whatever model the session is using; subagents inherit it. Use for large multi-area work such as a batch of features, a sweep of improvements or a refactor.
argument-hint: "<the job, in a sentence or two>"
---

# /team: several agents, one result

Job: $ARGUMENTS

## 1. Plan the split (you, the lead)

- Read `AGENTS.md`. Look at what the job touches (`git ls-files`, grep) before dividing it.
- Make **3 to 6 areas** with **disjoint file ownership**. Good cuts for Folio:
  backend (`backend/`, `tests/test_*.py`), UI components (`src/*.tsx` except shared shells),
  existing stylesheets and the dark theme (`src/*.css`, `scripts/dark-theme.mjs`),
  a single feature (new files plus a one-line wiring edit), tooling/tests/docs/CI.
- Give shared hotspots to exactly one owner. `src/style.css`, `src/ui-simplify.css` and
  `src/App.tsx` have a few enormous lines: two agents editing them always conflict.
  Others add new files instead.
- Write each assignment as a standalone brief: goal, owned paths, forbidden paths, what "done"
  means, how to verify, and the report format. Agents start cold and do not see this chat.

## 2. Start the agents in parallel

For each area call the Agent tool with `subagent_type: "implementer"`, `isolation: "worktree"`
and `run_in_background: true`, all in one message so they run at the same time. Do not set
`model`: they inherit the model of this session. Add reviewers later, not at the start.

## 3. Integrate (only after every agent has reported)

For each agent branch, in order of least to most shared files:

```bash
git merge --no-ff --no-edit <agent-branch>
```

Resolve conflicts by keeping both sides' intent; if a conflict means two agents overlapped,
note it in your report. Do not force-push or rewrite history.

## 4. Verify and review

1. `node .claude/skills/verify-folio/scripts/verify.mjs` must pass (both suites, type check,
   build, UI audit with no problems).
2. Run `data-integrity-reviewer` on `git diff <start>..HEAD -- backend tests` and
   `ui-theme-reviewer` on `git diff <start>..HEAD -- src`, in parallel. Fix what they find.
3. Add a dated entry at the top of `STATUS.md`.

## 5. Report

What changed (counted from the agents' real, verified items, not from a target number),
what you checked with the real results, what is unverified, and what you did not do.
Never claim more items than were actually delivered.

## Notes

- A second opinion on a hard design question: use the advisor sparingly (`advisorModel` in
  `.claude/settings.json`, currently Sonnet 5.5).
- Agents run tests once at the end of their batch, not per item; you run the full verify once after merging.
- Subagents cannot start their own subagents; keep the lead (you) in charge of coordination.
- Do not push or open a pull request unless Wright asked.
