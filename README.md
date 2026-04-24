# cc-dashboard

Real-time dashboard for native Claude Code subagent orchestration.

Watches `~/.claude/projects/**/*.jsonl` and Claude Code hook events to surface,
for every running session and subagent: who is working, what they're doing,
elapsed time, tokens used, original task, central todo list status.

## Stack

- Backend: FastAPI + SSE, `watchfiles` for JSONL tailing, in-memory state
- Frontend: Vite + React 19 + TypeScript + Tailwind v4
- No DB — pure live view

## Install

```bash
cd ~/Claude/Projects/cc-dashboard
./scripts/install.sh
```

## Run

```bash
# Dev (HMR frontend on :5174 + reloading backend on :7334)
./scripts/dev.sh

# Production-style (backend serves built frontend on :7334)
./scripts/start.sh
```

Open http://127.0.0.1:7334 (or http://127.0.0.1:5174 in dev).

## Wire up the hooks

The dashboard works without hooks (it tails JSONL files), but hooks give
instant updates and reliable subagent → orchestrator parent linking.

Merge `hooks/settings.snippet.json` into `~/.claude/settings.json`. The
emitter script is fire-and-forget with a 1s timeout, so a dead dashboard
never slows down Claude Code.

## Data sources

| Source | What it gives |
|---|---|
| `~/.claude/projects/<dir>/<uuid>.jsonl` | Messages, tool calls, token usage per session |
| `~/.claude/todos/<uuid>-agent-<uuid>.json` | TodoWrite state per session |
| Hook POST `/hooks/event` | Instant tool-call events, subagent spawn metadata |

## Endpoints

- `GET /api/state` — current snapshot
- `GET /api/events` — SSE stream
- `POST /hooks/event` — Claude Code hook receiver
- `GET /api/health` — health check
