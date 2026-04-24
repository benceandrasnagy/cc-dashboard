#!/usr/bin/env bash
# PostToolUse hook: auto-format files written/edited by Claude Code.
# Runs after Write or Edit tool calls. Detects file type and applies
# the project's formatter if installed. Never blocks (exits 0 always).
#
# Supported: Python (ruff/black), JS/TS (prettier), Go (gofmt),
#            Rust (rustfmt), Shell (shfmt)

set -euo pipefail

INPUT=$(cat)
TOOL=$(echo "$INPUT" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_name',''))" 2>/dev/null)

if [[ "$TOOL" != "Write" && "$TOOL" != "Edit" ]]; then
  exit 0
fi

FILE=$(echo "$INPUT" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_input',{}).get('file_path',''))" 2>/dev/null)

if [[ -z "$FILE" || ! -f "$FILE" ]]; then
  exit 0
fi

EXT="${FILE##*.}"

format_file() {
  case "$EXT" in
    py)
      if command -v ruff &>/dev/null; then
        ruff format --quiet "$FILE" 2>/dev/null
      elif command -v black &>/dev/null; then
        black --quiet "$FILE" 2>/dev/null
      fi
      ;;
    js|jsx|ts|tsx|json|css|scss|html|md|yaml|yml)
      # Use project-local prettier first, then global
      if [[ -f "$(dirname "$FILE")/node_modules/.bin/prettier" ]]; then
        "$(dirname "$FILE")/node_modules/.bin/prettier" --write --log-level silent "$FILE" 2>/dev/null
      elif command -v prettier &>/dev/null; then
        prettier --write --log-level silent "$FILE" 2>/dev/null
      fi
      ;;
    go)
      if command -v gofmt &>/dev/null; then
        gofmt -w "$FILE" 2>/dev/null
      fi
      ;;
    rs)
      if command -v rustfmt &>/dev/null; then
        rustfmt --edition 2021 "$FILE" 2>/dev/null
      fi
      ;;
    sh|bash)
      if command -v shfmt &>/dev/null; then
        shfmt -w -i 2 "$FILE" 2>/dev/null
      fi
      ;;
  esac
}

# Run in background so it doesn't slow down Claude Code's response
format_file &

exit 0
