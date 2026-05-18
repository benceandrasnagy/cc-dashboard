from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator

from .models import AgentInfo, DashboardState, TodoItem, TokenUsage

# Sessions older than this with no activity are dropped from the live view.
LIVE_WINDOW = timedelta(minutes=20)
TODOS_DIR = Path.home() / ".claude" / "todos"


class StateStore:
    """Thread-safe in-memory dashboard state with async event broadcast."""

    def __init__(self) -> None:
        self._state = DashboardState()
        self._lock = asyncio.Lock()
        self._subscribers: set[asyncio.Queue[dict]] = set()
        self._file_offsets: dict[str, int] = {}  # transcript path -> byte offset

    # ---------- subscriber plumbing ----------

    def subscribe(self) -> asyncio.Queue[dict]:
        q: asyncio.Queue[dict] = asyncio.Queue(maxsize=256)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict]) -> None:
        self._subscribers.discard(q)

    async def _broadcast(self, payload: dict) -> None:
        dead: list[asyncio.Queue[dict]] = []
        for q in self._subscribers:
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                dead.append(q)
        for q in dead:
            self._subscribers.discard(q)

    # ---------- file offset tracking ----------

    def get_offset(self, path: str) -> int:
        return self._file_offsets.get(path, 0)

    def set_offset(self, path: str, offset: int) -> None:
        self._file_offsets[path] = offset

    # ---------- agent mutations ----------

    async def upsert_agent(
        self,
        session_id: str,
        *,
        project_dir: str,
        transcript_path: str,
        timestamp: datetime,
        cwd: str = "",
        git_branch: str = "",
        tmux_pane: str | None = None,
        tmux_socket: str | None = None,
        pid: int | None = None,
    ) -> AgentInfo:
        async with self._lock:
            agent = self._state.agents.get(session_id)
            if agent is None:
                agent = AgentInfo(
                    session_id=session_id,
                    project_dir=project_dir,
                    transcript_path=transcript_path,
                    started_at=timestamp,
                    last_activity_at=timestamp,
                    cwd=cwd,
                    git_branch=git_branch,
                    tmux_pane=tmux_pane,
                    tmux_socket=tmux_socket,
                    pid=pid,
                )
                self._state.agents[session_id] = agent
            else:
                if timestamp > agent.last_activity_at:
                    agent.last_activity_at = timestamp
                if cwd and not agent.cwd:
                    agent.cwd = cwd
                if git_branch and not agent.git_branch:
                    agent.git_branch = git_branch
                # Control metadata: backfill once, then trust the recorded value.
                # Hook events fire across many tool calls, so we'd otherwise overwrite
                # on every event — harmless but pointless broadcast churn.
                if tmux_pane and not agent.tmux_pane:
                    agent.tmux_pane = tmux_pane
                if tmux_socket and not agent.tmux_socket:
                    agent.tmux_socket = tmux_socket
                if pid and not agent.pid:
                    agent.pid = pid
            return agent

    def get(self, session_id: str) -> AgentInfo | None:
        return self._state.agents.get(session_id)

    async def record_message(
        self,
        session_id: str,
        *,
        model: str | None,
        usage: TokenUsage | None,
        timestamp: datetime,
        assistant_text: str = "",
    ) -> None:
        async with self._lock:
            agent = self._state.agents.get(session_id)
            if not agent:
                return
            agent.message_count += 1
            if model:
                agent.model = model
            if usage:
                agent.tokens.add(usage)
            if timestamp > agent.last_activity_at:
                agent.last_activity_at = timestamp
            if assistant_text:
                agent.last_assistant_text = assistant_text[:240]
                agent.last_assistant_at = timestamp
            # Assistant replied → no longer "thinking" on the prior user prompt.
            agent.thinking = False
        await self._broadcast({"event": "agent_update", "data": agent.model_dump(mode="json")})

    async def record_tool_call(
        self,
        session_id: str,
        *,
        tool_name: str,
        tool_input: dict,
        timestamp: datetime,
    ) -> None:
        action = _summarize_tool_call(tool_name, tool_input)
        async with self._lock:
            agent = self._state.agents.get(session_id)
            if not agent:
                return
            agent.tool_call_count += 1
            agent.last_action = action
            if timestamp > agent.last_activity_at:
                agent.last_activity_at = timestamp
            # Subagent spawn detection
            if tool_name == "Agent":
                # The orchestrator just kicked off a subagent. Note in the action.
                desc = tool_input.get("description", "")
                if desc:
                    agent.last_action = f"Spawning subagent: {desc}"
            agent_dump = agent.model_dump(mode="json")
        await self._broadcast({"event": "agent_update", "data": agent_dump})

    async def record_user_prompt(
        self, session_id: str, *, prompt: str, timestamp: datetime
    ) -> None:
        """First user prompt for a session becomes the task description.

        Also sets `thinking=True` — the assistant has work to do and we mark
        the card "thinking" until the next assistant message lands.
        """
        async with self._lock:
            agent = self._state.agents.get(session_id)
            if not agent:
                return
            if not agent.task_prompt:
                agent.task_prompt = prompt[:2000]
                agent.task_description = _first_line(prompt)[:200]
            if timestamp > agent.last_activity_at:
                agent.last_activity_at = timestamp
            agent.thinking = True
            agent_dump = agent.model_dump(mode="json")
        await self._broadcast({"event": "agent_update", "data": agent_dump})

    async def set_paused(self, session_id: str, *, paused: bool) -> AgentInfo | None:
        async with self._lock:
            agent = self._state.agents.get(session_id)
            if not agent:
                return None
            agent.status = "paused" if paused else "running"
            if not paused:
                # Resuming clears any queued prompt — the caller is responsible
                # for actually sending it before this is called.
                agent.queued_prompt = ""
            agent_dump = agent.model_dump(mode="json")
        await self._broadcast({"event": "agent_update", "data": agent_dump})
        return agent

    async def set_queued_prompt(self, session_id: str, *, text: str) -> AgentInfo | None:
        async with self._lock:
            agent = self._state.agents.get(session_id)
            if not agent:
                return None
            agent.queued_prompt = text[:2000]
            agent_dump = agent.model_dump(mode="json")
        await self._broadcast({"event": "agent_update", "data": agent_dump})
        return agent

    async def mark_finished(self, session_id: str, *, timestamp: datetime) -> None:
        async with self._lock:
            agent = self._state.agents.get(session_id)
            if not agent:
                return
            agent.status = "done"
            agent.finished_at = timestamp
            agent_dump = agent.model_dump(mode="json")
        await self._broadcast({"event": "agent_finished", "data": agent_dump})

    async def annotate_from_hook(
        self,
        session_id: str,
        *,
        role: str | None = None,
        parent_session_id: str | None = None,
        is_background: bool | None = None,
        task_description: str | None = None,
        task_prompt: str | None = None,
    ) -> None:
        async with self._lock:
            agent = self._state.agents.get(session_id)
            if not agent:
                return
            if role:
                agent.role = role
            if parent_session_id:
                agent.parent_session_id = parent_session_id
            if is_background is not None:
                agent.is_background = is_background
            if task_description and not agent.task_description:
                agent.task_description = task_description[:200]
            if task_prompt and not agent.task_prompt:
                agent.task_prompt = task_prompt[:2000]
            agent_dump = agent.model_dump(mode="json")
        await self._broadcast({"event": "agent_update", "data": agent_dump})

    # ---------- todos ----------

    async def refresh_todos_for_active(self) -> None:
        """Scan ~/.claude/todos for files matching active session ids and update."""
        if not TODOS_DIR.exists():
            return
        async with self._lock:
            active_ids = {sid for sid, a in self._state.agents.items() if a.status == "running"}
        if not active_ids:
            return
        import json

        for f in TODOS_DIR.iterdir():
            if not f.is_file():
                continue
            session_match = next((sid for sid in active_ids if sid in f.name), None)
            if not session_match:
                continue
            try:
                raw = json.loads(f.read_text() or "[]")
            except Exception:
                continue
            todos = [TodoItem.model_validate(item) for item in raw if isinstance(item, dict)]
            async with self._lock:
                agent = self._state.agents.get(session_match)
                if agent:
                    agent.todos = todos

    # ---------- snapshot / pruning ----------

    def snapshot(self) -> dict:
        self._prune_stale()
        return self._state.model_dump(mode="json")

    def _prune_stale(self) -> None:
        cutoff = datetime.utcnow() - LIVE_WINDOW
        # Remove sessions that are finished or quiesced AND have no activity in the cutoff window.
        # "idle" is a terminal-ish state for our purposes: a quiet session that may never receive
        # an explicit Stop event (e.g. process killed, hook drop) should not pile up forever.
        stale = [
            sid
            for sid, a in self._state.agents.items()
            if a.status in ("done", "failed", "idle") and a.last_activity_at < cutoff
        ]
        for sid in stale:
            self._state.agents.pop(sid, None)
        # Mark idle long-quiet running sessions
        for a in self._state.agents.values():
            if a.status == "running" and a.last_activity_at < cutoff:
                a.status = "idle"
        self._state.last_updated = datetime.utcnow()


# ---------- helpers ----------


def _first_line(text: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line:
            return line
    return ""


def _summarize_tool_call(name: str, inp: dict) -> str:
    if name == "Bash":
        cmd = inp.get("command", "")
        return f"Bash: {cmd[:120]}"
    if name in {"Read", "Edit", "Write", "NotebookEdit"}:
        return f"{name}: {inp.get('file_path', '')}"
    if name == "Glob":
        return f"Glob: {inp.get('pattern', '')}"
    if name == "Grep":
        return f"Grep: {inp.get('pattern', '')}"
    if name == "Agent":
        return f"Agent[{inp.get('subagent_type', 'general')}]: {inp.get('description', '')}"
    if name == "TodoWrite":
        return "TodoWrite: updated task list"
    if name.startswith("mcp__"):
        return f"MCP: {name.split('__', 2)[-1]}"
    return name


def iter_jsonl(path: Path, start_offset: int) -> Iterator[tuple[str, int]]:
    """Yield (line, new_offset) starting from the given byte offset."""
    try:
        with path.open("rb") as f:
            f.seek(start_offset)
            buf = b""
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                buf += chunk
            current = start_offset
            for raw in buf.splitlines(keepends=True):
                if raw.endswith(b"\n"):
                    current += len(raw)
                    line = raw.decode("utf-8", errors="replace").rstrip("\n")
                    if line:
                        yield line, current
                else:
                    # partial trailing line — leave for next pass
                    break
    except FileNotFoundError:
        return
