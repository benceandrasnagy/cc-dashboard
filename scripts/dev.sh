#!/usr/bin/env bash
# Run backend (port 7334) and frontend dev server (port 5174) together.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# shellcheck disable=SC1091
source .venv/bin/activate

cleanup() {
  echo
  echo "→ Shutting down"
  kill 0 2>/dev/null || true
}
trap cleanup EXIT INT TERM

(
  cd "$ROOT/backend"
  PYTHONPATH="$ROOT/backend" python -m uvicorn app.main:app \
    --host 127.0.0.1 --port 7334 --reload
) &

(
  cd "$ROOT/frontend"
  if command -v pnpm >/dev/null 2>&1; then
    pnpm dev
  else
    npm run dev
  fi
) &

wait
