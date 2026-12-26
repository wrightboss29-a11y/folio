---
name: verify
description: Check a Folio change by really running it before committing code. Docs and copy edits need only a read.
---
1. `sh scripts/check.sh` (matching tests and type check).
2. If something on screen changed: `node .claude/skills/verify-folio/scripts/verify.mjs --serve` in the
   background (TEST data, temp folder, http://127.0.0.1:14173). Use the changed part at 1280px and
   380px, try one input that should be refused or one empty state, show a screenshot, stop the process.
3. A job with several changes: `/verify-folio --changed <start commit>` once at the end.
