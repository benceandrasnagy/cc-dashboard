from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

AgentStatus = Literal["running", "idle", "done", "failed", "paused"]
TodoStatus = Literal["pending", "in_progress", "completed"]


class TokenUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0

    @property
    def total(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.cache_read_input_tokens
            + self.cache_creation_input_tokens
        )

    def add(self, other: "TokenUsage") -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.cache_read_input_tokens += other.cache_read_input_tokens
        self.cache_creation_input_tokens += other.cache_creation_input_tokens


class TodoItem(BaseModel):
    content: str
    status: TodoStatus
    active_form: str = Field(alias="activeForm", default="")

    model_config = {"populate_by_name": True}


class AgentInfo(BaseModel):
    session_id: str
    project_dir: str
    parent_session_id: str | None = None
    role: str = "main"  # "main" | subagent_type (developer, reviewer, ...) | "subagent"
    task_description: str = ""
    task_prompt: str = ""
    status: AgentStatus = "running"
    started_at: datetime
    last_activity_at: datetime
    finished_at: datetime | None = None
    last_action: str = ""  # human-readable: "Reading foo.py", "Running bash: pytest"
    cwd: str = ""
    git_branch: str = ""
    model: str = ""
    tokens: TokenUsage = Field(default_factory=TokenUsage)
    message_count: int = 0
    tool_call_count: int = 0
    todos: list[TodoItem] = Field(default_factory=list)
    is_background: bool = False
    transcript_path: str = ""

    # Control channel — populated from hook events when the agent runs inside tmux.
    # When tmux_pane is None the dashboard's control buttons stay disabled.
    tmux_pane: str | None = None
    tmux_socket: str | None = None
    pid: int | None = None

    # Last assistant-visible output (first non-empty line, truncated). Derived from JSONL.
    last_assistant_text: str = ""
    last_assistant_at: datetime | None = None

    # True while the user/system prompt is awaiting an assistant reply — the "thinking" pulse.
    thinking: bool = False

    # Resume-time queued prompt; set by /prompt (submit=false) or /interrupt-with-text.
    queued_prompt: str = ""

    @property
    def elapsed_seconds(self) -> float:
        end = self.finished_at or self.last_activity_at
        return (end - self.started_at).total_seconds()


class DashboardState(BaseModel):
    agents: dict[str, AgentInfo] = Field(default_factory=dict)
    last_updated: datetime = Field(default_factory=datetime.utcnow)


class StreamEvent(BaseModel):
    """Server-sent event payload."""

    event: Literal["state", "agent_update", "agent_finished", "tick"]
    data: dict
