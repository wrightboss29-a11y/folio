#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -f backend/server.py ]; then
  cd ..
fi
umask 077
# Never write bytecode into the signed app, where the bundled Python lives.
export PYTHONDONTWRITEBYTECODE=1
# An explicit data directory wins. Preserve an existing source installation's
# data, otherwise use a writable location in this Mac user's home directory.
if [ -n "${FOLIO_DATA_DIR:-}" ]; then
  DATA_DIR="$FOLIO_DATA_DIR"
elif [ -f "$PWD/data/folio.sqlite3" ]; then
  DATA_DIR="$PWD/data"
else
  DATA_DIR="$HOME/Library/Application Support/Folio"
fi
mkdir -p "$DATA_DIR"

python_ok() {
  "$1" -c 'import sys, sqlite3, ssl; sys.exit(sys.version_info < (3, 11))' 2>/dev/null
}

if [ -n "${FOLIO_PYTHON:-}" ]; then
  if ! python_ok "$FOLIO_PYTHON"; then
    echo "FOLIO_PYTHON must point to Python 3.11 or newer with SQLite and SSL." >&2
    exit 1
  fi
else
  # Finder launches with a smaller PATH than Terminal.
  for candidate in "$DATA_DIR/.venv/bin/python" "$PWD/.venv/bin/python" "$PWD/python/$(uname -m)/bin/python3" \
    /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3; do
    if [ -x "$candidate" ] && python_ok "$candidate"; then
      FOLIO_PYTHON="$candidate"
      break
    fi
  done
  if [ -z "${FOLIO_PYTHON:-}" ]; then
    if [ "$(command -v python3 || true)" != /usr/bin/python3 ] && python_ok python3; then
      FOLIO_PYTHON=python3
    else
      echo "Install Python 3.11 or newer for Mac, then open Folio again." >&2
      exit 1
    fi
  fi
fi
exec "$FOLIO_PYTHON" -B scripts/open_folio_mac.py --data-dir "$DATA_DIR" --app-window "$@"
