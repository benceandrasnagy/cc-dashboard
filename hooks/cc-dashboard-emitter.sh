#!/usr/bin/env bash
# cc-dashboard hook emitter.
# Reads the Claude Code hook JSON from stdin and forwards it to the dashboard.
# NEVER blocks or fails the tool call — exits 0 unconditionally.

set +e
INPUT=$(cat)

ENDPOINT="${CC_DASH_URL:-http://127.0.0.1:7334}/hooks/event"

# Fire-and-forget POST with a tight timeout so a dead dashboard never slows Claude.
curl -X POST \
     -H "Content-Type: application/json" \
     --data-binary "$INPUT" \
     --max-time 1 \
     --connect-timeout 1 \
     -s -o /dev/null \
     "$ENDPOINT" >/dev/null 2>&1 &

exit 0
