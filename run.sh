#!/usr/bin/env bash
# One-command start: creates the Python environment, builds the web app if needed, and serves
# everything on http://127.0.0.1:8000 (this computer only).
set -euo pipefail
cd "$(dirname "$0")"

# Find Python 3.10 or newer (override with PYTHON=/path/to/python ./run.sh).
PY=${PYTHON:-}
if [ -z "$PY" ]; then
  for c in python3.13 python3.12 python3.11 python3.10 python3 python; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then PY=$c; break; fi
  done
fi
if [ -z "$PY" ]; then
  echo "Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/ (or: brew install python@3.12), then run ./run.sh again." >&2
  exit 1
fi
command -v node >/dev/null 2>&1 || [ -f frontend/dist/index.html ] || { echo "Node.js 18 or newer is needed to build the web app: https://nodejs.org" >&2; exit 1; }

if [ ! -x .venv/bin/python ]; then
  echo "First run: setting up Python packages (about a minute)..."
  "$PY" -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r requirements.txt
fi

if [ ! -f frontend/dist/index.html ]; then
  echo "First run: building the web app (about a minute)..."
  (cd frontend && npm install --no-audit --no-fund && npm run build)
fi

echo "Donation Reconciliation Assistant -> http://127.0.0.1:${PORT:-8000}"
exec .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
