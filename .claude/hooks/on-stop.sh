#!/bin/bash
# Stop hook: a cloud session may not finish while scripts/check.sh fails.
[ "$CLAUDE_CODE_REMOTE" = "true" ] || exit 0
cd "$CLAUDE_PROJECT_DIR" || exit 2

# Same code as the last pass: do not run the suites again.
state=$( { git rev-parse HEAD; git diff HEAD; git ls-files -o --exclude-standard | tee /dev/stderr | git hash-object --stdin-paths; } 2>&1 | git hash-object --stdin)
[ "$(cat "${TMPDIR:-/tmp}"/folio-check.passed 2>/dev/null)" = "$state" ] && exit 0

if bash scripts/check.sh > "${TMPDIR:-/tmp}"/folio-check.log 2>&1 < /dev/null; then
  echo "$state" > "${TMPDIR:-/tmp}"/folio-check.passed; rm -f "${TMPDIR:-/tmp}"/folio-check.tries; exit 0
fi

# Still failing after three tries: let Claude stop, and say so.
echo try >> "${TMPDIR:-/tmp}"/folio-check.tries
if [ "$(wc -l < "${TMPDIR:-/tmp}"/folio-check.tries)" -gt 3 ]; then
  rm -f "${TMPDIR:-/tmp}"/folio-check.tries
  echo '{"systemMessage": "scripts/check.sh is still failing after three tries"}'
  exit 0
fi

echo "scripts/check.sh failed:" >&2
tail -n 80 "${TMPDIR:-/tmp}"/folio-check.log | tail -c 8000 >&2
echo "Do not skip or weaken a test to pass. If a check is wrong or unreachable, say what is blocking you." >&2
exit 2
