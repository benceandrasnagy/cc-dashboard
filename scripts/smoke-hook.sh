#!/usr/bin/env bash
# Emit a few synthetic hook events to verify the dashboard live-updates.
set -euo pipefail

URL="${CC_DASH_URL:-http://127.0.0.1:7334}/hooks/event"
NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ)
ORCH_SID="smoke-orchestrator-$(date +%s)"
SUB_SID="smoke-subagent-$(date +%s)"

post() {
  curl -s -X POST -H "Content-Type: application/json" --data-binary "$1" "$URL" >/dev/null
}

# 1. Orchestrator submits a user prompt
post "$(cat <<JSON
{
  "hook_event_name": "UserPromptSubmit",
  "session_id": "$ORCH_SID",
  "cwd": "$HOME/Projects/demo",
  "prompt": "Smoke test: build a feature with a subagent",
  "timestamp": "$NOW"
}
JSON
)"

# 2. Orchestrator calls the Agent tool to spawn a developer subagent
post "$(cat <<JSON
{
  "hook_event_name": "PreToolUse",
  "session_id": "$ORCH_SID",
  "cwd": "$HOME/Projects/demo",
  "tool_name": "Agent",
  "tool_input": {
    "subagent_type": "developer",
    "description": "Implement the login form",
    "prompt": "Please implement the login form in src/auth/Login.tsx",
    "run_in_background": true
  },
  "timestamp": "$NOW"
}
JSON
)"

# 3. Subagent submits the user prompt (matches the spawn above)
post "$(cat <<JSON
{
  "hook_event_name": "UserPromptSubmit",
  "session_id": "$SUB_SID",
  "cwd": "$HOME/Projects/demo",
  "prompt": "Please implement the login form in src/auth/Login.tsx",
  "timestamp": "$NOW"
}
JSON
)"

# 4. Subagent runs a Read
post "$(cat <<JSON
{
  "hook_event_name": "PreToolUse",
  "session_id": "$SUB_SID",
  "cwd": "$HOME/Projects/demo",
  "tool_name": "Read",
  "tool_input": {"file_path": "src/auth/Login.tsx"},
  "timestamp": "$NOW"
}
JSON
)"

echo "Posted 4 synthetic events. Orchestrator: $ORCH_SID  Subagent: $SUB_SID"
