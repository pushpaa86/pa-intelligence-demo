#!/bin/sh
# Shows the public demo privately on port 8080, before anything is published.
set -e
cd "$(dirname "$0")"
(cd frontend && VITE_SITE=1 npm run build)
cd backend
rm -f demo.db
GROQ_API_KEY= OPENAI_API_KEY= PUBLIC_DEMO=1 DATABASE_URL=sqlite:///./demo.db exec "${PYTHON:-python3}" -m uvicorn app.public:site --port 8080
