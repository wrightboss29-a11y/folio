#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
FOLIO_PYTHON="${FOLIO_PYTHON:-python3}"
exec "$FOLIO_PYTHON" -m backend.server "$@"
