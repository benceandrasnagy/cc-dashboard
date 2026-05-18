from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

import orjson
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from .control import ControlError, interrupt, kill_pid, press_enter, send_text
from .parser import parse_timestamp
from .state import StateStore
from .watcher import heartbeat_loop, seed_recent_sessions, todos_refresh_loop, watch_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s | %(message)s",
)
log = logging.getLogger("cc-dashboard")

store = StateStore()
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    log.info("Starting cc-dashboard backend")
    await seed_recent_sessions(store)
    tasks = [
        asyncio.create_task(watch_loop(store), name="watch_loop"),
        asyncio.create_task(todos_refresh_loop(store), name="todos_refresh"),
        asyncio.create_task(heartbeat_loop(store), name="heartbeat"),
    ]
    try:
        yield
    finally:
        for t in tasks:
            t.cancel()
        for t in tasks:
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass


app = FastAPI(title="cc-dashboard", default_response_class=ORJSONResponse, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/state")
async def get_state() -> dict:
    return store.snapshot()


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True, "agents": len(store.snapshot()["agents"])}


@app.get("/api/events")
async def events(request: Request) -> EventSourceResponse:
    queue = store.subscribe()

    async def stream() -> AsyncIterator[dict]:
        # initial snapshot
        yield {"event": "state", "data": orjson.dumps(store.snapshot()).decode()}
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield {"event": "ping", "data": "{}"}
                    continue
                yield {
                    "event": payload.get("event", "agent_update"),
                    "data": orjson.dumps(payload.get("data", {})).decode(),
                }
        finally:
            store.unsubscribe(queue)

    return EventSourceResponse(stream())


# ------------------- hook receiver -------------------


class HookEvent(BaseModel):
    """Generic envelope from the cc-dashboard-hook.sh emitter."""

    hook_event_name: str  # PreToolUse | PostToolUse | SubagentStop | Stop | UserPromptSubmit
    session_id: str
    parent_session_id: str | None = None
    transcript_path: str | None = None
    cwd: str | None = None
    tool_name: str | None = None
    tool_input: dict | None = None
    tool_response: dict | None = None
    subagent_type: str | None = None
    description: str | None = None
    prompt: str | None = None
    is_background: bool | None = None
    timestamp: str | None = None
    # Control-channel metadata injected by the hook emitter when the Claude
    # session runs inside tmux. Optional — sessions outside tmux send None
    # and the dashboard renders their control buttons as disabled.
    tmux_pane: str | None = None
    tmux_socket: str | None = None
    pid: int | None = None


@app.post("/hooks/event")
async def hook_event(evt: HookEvent) -> dict:
    ts = parse_timestamp(evt.timestamp)
    project_dir = ""
    if evt.transcript_path:
        project_dir = Path(evt.transcript_path).parent.name
    await store.upsert_agent(
        evt.session_id,
        project_dir=project_dir,
        transcript_path=evt.transcript_path or "",
        timestamp=ts,
        cwd=evt.cwd or "",
        tmux_pane=evt.tmux_pane,
        tmux_socket=evt.tmux_socket,
        pid=evt.pid,
    )

    name = evt.hook_event_name

    # When the orchestrator calls the Agent tool, we know a subagent is being launched.
    # We can't yet know its session_id (the subagent picks one when it starts), but we
    # tag the orchestrator's last action and stash a pending spawn for prompt-matching.
    if name == "PreToolUse" and evt.tool_name == "Agent":
        sub_type = (evt.tool_input or {}).get("subagent_type", "general-purpose")
        desc = (evt.tool_input or {}).get("description", "")
        bg = (evt.tool_input or {}).get("run_in_background", False)
        await store.record_tool_call(
            evt.session_id,
            tool_name="Agent",
            tool_input=evt.tool_input or {},
            timestamp=ts,
        )
        # Stash for later subagent matching
        prompt = (evt.tool_input or {}).get("prompt", "")
        _pending_spawns.append(
            {
                "parent": evt.session_id,
                "subagent_type": sub_type,
                "description": desc,
                "prompt": prompt,
                "is_background": bool(bg),
                "ts": ts,
            }
        )

    elif name == "UserPromptSubmit":
        # If this user prompt matches a pending spawn, this session IS the subagent.
        match = _match_pending_spawn(evt.prompt or "")
        if match:
            await store.annotate_from_hook(
                evt.session_id,
                role=match["subagent_type"],
                parent_session_id=match["parent"],
                is_background=match["is_background"],
                task_description=match["description"],
                task_prompt=match["prompt"],
            )
        # Mirror the JSONL-parser path: record the user prompt so the "thinking"
        # indicator lights up immediately, without waiting for the watchfiles
        # debounce on the transcript file.
        if evt.prompt:
            await store.record_user_prompt(evt.session_id, prompt=evt.prompt, timestamp=ts)

    elif name == "SubagentStop":
        await store.mark_finished(evt.session_id, timestamp=ts)

    elif name == "Stop":
        # Top-level session stop — keep visible briefly, mark finished.
        await store.mark_finished(evt.session_id, timestamp=ts)

    return {"ok": True}


# ------------------- pending spawn buffer -------------------


_pending_spawns: list[dict] = []


def _match_pending_spawn(prompt: str) -> dict | None:
    if not prompt or not _pending_spawns:
        return None
    needle = prompt.strip()[:200]
    for i, p in enumerate(_pending_spawns):
        if p["prompt"][:200] == needle:
            return _pending_spawns.pop(i)
    return None


# ------------------- control endpoints -------------------


class PromptBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    submit: bool = True


class KillBody(BaseModel):
    force: bool = False


def _require_agent(session_id: str):
    agent = store.get(session_id)
    if not agent:
        raise HTTPException(status_code=404, detail="agent not found")
    return agent


def _result_or_502(result) -> dict:
    if not result.ok:
        # 502 = upstream (tmux / kernel) refused the action. The agent is real,
        # we just couldn't drive it. Keep the detail short — frontend toasts it.
        raise HTTPException(status_code=502, detail=result.detail or "control failed")
    return {"ok": True, "detail": result.detail}


@app.post("/api/agents/{session_id}/kill")
async def control_kill(session_id: str, body: KillBody | None = None) -> dict:
    agent = _require_agent(session_id)
    body = body or KillBody()
    result = kill_pid(agent.pid, force=body.force)
    return _result_or_502(result)


@app.post("/api/agents/{session_id}/interrupt")
async def control_interrupt(session_id: str) -> dict:
    """Pause — sends Escape into the pane, marks the agent paused."""
    agent = _require_agent(session_id)
    try:
        result = interrupt(agent.tmux_pane, agent.tmux_socket)
    except ControlError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    if result.ok:
        await store.set_paused(session_id, paused=True)
    return _result_or_502(result)


@app.post("/api/agents/{session_id}/resume")
async def control_resume(session_id: str) -> dict:
    """Resume — if a queued prompt is buffered, type it and submit. Otherwise
    just press Enter (recovery-style nudge, same pattern as the watchdog)."""
    agent = _require_agent(session_id)
    try:
        if agent.queued_prompt:
            result = send_text(agent.tmux_pane, agent.tmux_socket, agent.queued_prompt, submit=True)
        else:
            result = press_enter(agent.tmux_pane, agent.tmux_socket)
    except ControlError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    if result.ok:
        await store.set_paused(session_id, paused=False)
    return _result_or_502(result)


@app.post("/api/agents/{session_id}/prompt")
async def control_prompt(session_id: str, body: PromptBody) -> dict:
    """Inject a prompt into the running session. submit=true sends Enter so
    the agent processes it now; submit=false queues it (visible in UI) and
    /resume will send it later."""
    agent = _require_agent(session_id)
    if not body.submit:
        await store.set_queued_prompt(session_id, text=body.text)
        return {"ok": True, "detail": "prompt queued"}
    try:
        result = send_text(agent.tmux_pane, agent.tmux_socket, body.text, submit=True)
    except ControlError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _result_or_502(result)


@app.post("/api/agents/{session_id}/recover")
async def control_recover(session_id: str) -> dict:
    """Minimal recovery nudge — a single Enter. Matches the watchdog scope rule
    (feedback_watchdog_scope.md): no source touches, no aggressive intervention."""
    agent = _require_agent(session_id)
    try:
        result = press_enter(agent.tmux_pane, agent.tmux_socket)
    except ControlError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return _result_or_502(result)


# ------------------- frontend mount -------------------

if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
else:

    @app.get("/")
    async def root_placeholder() -> Response:
        return Response(
            "cc-dashboard backend is up. Build the frontend (cd frontend && pnpm build) "
            "or run vite dev separately.",
            media_type="text/plain",
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=os.getenv("CC_DASH_HOST", "127.0.0.1"),
        port=int(os.getenv("CC_DASH_PORT", "7334")),
        log_level="info",
    )
