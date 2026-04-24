#!/usr/bin/env bash
# Production-style start: build frontend, backend serves it from /.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# shellcheck disable=SC1091
source .venv/bin/activate

if [[ ! -d frontend/dist ]] || [[ -n "${REBUILD:-}" ]]; then
  echo "→ Building frontend"
  cd frontend
  if command -v pnpm >/dev/null 2>&1; then
    pnpm build
  else
    npm run build
  fi
  cd "$ROOT"
fi

echo "→ Starting backend on http://127.0.0.1:${CC_DASH_PORT:-7334}"
cd backend
PYTHONPATH="$ROOT/backend" python -m uvicorn app.main:app \
  --host "${CC_DASH_HOST:-127.0.0.1}" --port "${CC_DASH_PORT:-7334}"
