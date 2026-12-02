#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")"
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3,10))' 2>/dev/null; then
  echo 'Use PROSPECTRA.app, or install Python 3.10+ to run the source edition.' >&2
  exit 1
fi
exec python3 app.py
