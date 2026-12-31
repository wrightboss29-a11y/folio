#!/bin/sh
# Fast gate: the suites that match what differs from the base branch, plus the type check.
# The UI audit is slow and stays in CI. Usage: sh scripts/check.sh [base]
cd "$(dirname "$0")/.." || exit 1
[ -d node_modules ] || npx --yes pnpm@10 install --frozen-lockfile || exit 1
python3 -c 'import pytest, exchange_calendars' 2>/dev/null || python3 -m pip install -q "trafilatura>=2.3.1,<2.4" "pypdf>=6.0,<7" "exchange-calendars>=4.13.4,<5" pytest || exit 1
base=${1:-origin/main}
# No shared history with the base (shallow clone, no remote): run every test instead of none.
git merge-base "$base" HEAD >/dev/null 2>&1 || exec node .claude/skills/verify-folio/scripts/verify.mjs --quick
exec node .claude/skills/verify-folio/scripts/verify.mjs --changed "$base" --quick
