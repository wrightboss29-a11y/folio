#!/usr/bin/env bash
# Builds the Claude desktop-app bundle of Folio into claude-desktop/pub (publish with Claude's artifact tools).
set -euo pipefail
cd "$(dirname "$0")/.."
pnpm install --frozen-lockfile
npx vite build --base ./ --outDir claude-desktop/.dist --emptyOutDir
python3 claude-desktop/package.py
node claude-desktop/check-bundle.mjs
