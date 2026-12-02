#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
exec "${FOLIO_PYTHON:-python3}" -m backend.research.worker
