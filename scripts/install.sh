#!/usr/bin/env bash
# Bootstrap the cc-dashboard environment (one-time setup).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "→ Setting up Python backend"
if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip
pip install -e .

echo "→ Installing frontend deps"
cd "$ROOT/frontend"
if command -v pnpm >/dev/null 2>&1; then
  pnpm install
elif command -v npm >/dev/null 2>&1; then
  npm install
else
  echo "Need pnpm or npm." >&2
  exit 1
fi

echo
echo "✓ Install complete."
echo "  Next: ./scripts/dev.sh   (runs backend + frontend)"
echo "       ./scripts/start.sh   (production: backend serves built frontend)"
