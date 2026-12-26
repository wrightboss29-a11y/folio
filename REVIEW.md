# Review instructions

The worst bug here: losing or changing Wright's holdings, history or settings, or showing a price
that was invented or stale as if it were real. Both are always Important.

- A claim about behavior needs a file and line as evidence.
- Buy/sell wording and order execution are Important.
- Schema changes must be additive and keep existing rows.
- If a bug is part of a pattern, say so, so every case gets fixed.
- Skip lockfiles, generated files and what CI already checks.
- Style and naming are nits; report five at most.
- On a re-review look only at what changed. Two rounds at most.
