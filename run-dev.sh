#!/usr/bin/env bash
# Starts the API (port 8000) and the Next.js app (port 3000).
set -e
cd "$(dirname "$0")"
(cd backend && pip install -q -r requirements.txt && python3 -m uvicorn app.main:app --reload --port 8000) &
API=$!
trap "kill $API 2>/dev/null" EXIT
cd frontend && npm install --no-audit --no-fund && npm run dev
