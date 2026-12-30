#!/bin/sh
# Runs the whole project without Docker. Then open port 5173.
set -e
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
"$PY" -m pip install -q -r backend/requirements.txt
[ -d frontend/node_modules ] || (cd frontend && npm install --no-audit --no-fund)
(cd backend && exec "$PY" -m uvicorn app.main:app --port 8000) &
API=$!
trap 'kill $API 2>/dev/null' EXIT INT TERM
cd frontend && npm run dev
