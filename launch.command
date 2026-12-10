#!/bin/bash
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  runtime=""
  for candidate in python3.13 python3.12 python3.11; do
    if command -v "$candidate" >/dev/null 2>&1; then runtime="$candidate"; break; fi
  done
  if [ -z "$runtime" ]; then
    echo 'Install Python 3.11, 3.12, or 3.13, then run this launcher again.'
    exit 1
  fi
  "$runtime" -m venv .venv
fi
if ! .venv/bin/python -c 'import fastapi, cv2, ultralytics' >/dev/null 2>&1; then
  .venv/bin/pip install -e '.[test]'
fi
echo 'Crosscut is opening at http://127.0.0.1:8000 — press Control-C to stop.'
exec .venv/bin/python -m app.launch
