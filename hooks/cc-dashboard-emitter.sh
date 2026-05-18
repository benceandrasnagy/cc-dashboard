#!/usr/bin/env bash
# cc-dashboard hook emitter.
# Reads the Claude Code hook JSON from stdin and forwards it to the dashboard.
# Injects tmux_pane / tmux_socket / pid so the dashboard can drive control actions
# (kill / interrupt / resume / prompt-injection) back into the right session.
# NEVER blocks or fails the tool call — exits 0 unconditionally.

set +e
INPUT=$(cat)

ENDPOINT="${CC_DASH_URL:-http://127.0.0.1:7334}/hooks/event"

# Inject tmux pane / socket / pid into the JSON envelope. python3 ships with
# macOS and handles JSON escaping safely; jq is not assumed.
PAYLOAD=$(
  TMUX_PANE="${TMUX_PANE:-}" \
  TMUX_SOCKET="${TMUX:-}" \
  CLAUDE_PID="${PPID:-}" \
  python3 - "$INPUT" <<'PY' 2>/dev/null
import json, os, sys
try:
    doc = json.loads(sys.argv[1])
    if not isinstance(doc, dict):
        raise ValueError
except Exception:
    # Pass the raw stdin through unmodified if it isn't a JSON object.
    sys.stdout.write(sys.argv[1])
    sys.exit(0)
pane = os.environ.get("TMUX_PANE") or None
sock = os.environ.get("TMUX_SOCKET") or None
pid_raw = os.environ.get("CLAUDE_PID") or ""
try:
    pid = int(pid_raw) if pid_raw else None
except ValueError:
    pid = None
if pane:
    doc["tmux_pane"] = pane
if sock:
    doc["tmux_socket"] = sock
if pid:
    doc["pid"] = pid
sys.stdout.write(json.dumps(doc))
PY
)

# Fall back to the raw input if the python step produced nothing (e.g. python3
# missing on PATH). We never want the hook to swallow the event entirely.
if [ -z "$PAYLOAD" ]; then
  PAYLOAD="$INPUT"
fi

# Fire-and-forget POST with a tight timeout so a dead dashboard never slows Claude.
curl -X POST \
     -H "Content-Type: application/json" \
     --data-binary "$PAYLOAD" \
     --max-time 1 \
     --connect-timeout 1 \
     -s -o /dev/null \
     "$ENDPOINT" >/dev/null 2>&1 &

exit 0
