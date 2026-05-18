from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

import orjson

from .models import TokenUsage
from .state import StateStore, iter_jsonl

log = logging.getLogger(__name__)


def parse_timestamp(s: str | None) -> datetime:
    if not s:
        return datetime.utcnow()
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return datetime.utcnow()


async def consume_jsonl_file(path: Path, store: StateStore) -> None:
    """Parse new lines from a JSONL session log and update state."""
    project_dir = path.parent.name
    offset = store.get_offset(str(path))
    new_offset = offset
    for line, new_offset in iter_jsonl(path, offset):
        try:
            evt = orjson.loads(line)
        except Exception:
            continue
        await _handle_event(evt, store, path=path, project_dir=project_dir)
    if new_offset != offset:
        store.set_offset(str(path), new_offset)


async def _handle_event(
    evt: dict[str, Any], store: StateStore, *, path: Path, project_dir: str
) -> None:
    etype = evt.get("type")
    session_id = evt.get("sessionId")
    timestamp = parse_timestamp(evt.get("timestamp"))
    if not session_id:
        return

    cwd = evt.get("cwd", "")
    git_branch = evt.get("gitBranch", "")

    await store.upsert_agent(
        session_id,
        project_dir=project_dir,
        transcript_path=str(path),
        timestamp=timestamp,
        cwd=cwd,
        git_branch=git_branch,
    )

    if etype == "user":
        msg = evt.get("message") or {}
        content = msg.get("content")
        text = _extract_text_from_content(content)
        # Only first non-tool-result user message becomes the task prompt
        if text and not _is_tool_result_only(content):
            await store.record_user_prompt(session_id, prompt=text, timestamp=timestamp)

    elif etype == "assistant":
        msg = evt.get("message") or {}
        usage_raw = msg.get("usage") or {}
        usage = TokenUsage(
            input_tokens=usage_raw.get("input_tokens", 0),
            output_tokens=usage_raw.get("output_tokens", 0),
            cache_read_input_tokens=usage_raw.get("cache_read_input_tokens", 0),
            cache_creation_input_tokens=usage_raw.get("cache_creation_input_tokens", 0),
        )
        assistant_text = _first_text_line(msg.get("content", []))
        await store.record_message(
            session_id,
            model=msg.get("model"),
            usage=usage,
            timestamp=timestamp,
            assistant_text=assistant_text,
        )
        # Walk tool_use blocks
        for block in msg.get("content", []) or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                await store.record_tool_call(
                    session_id,
                    tool_name=block.get("name", ""),
                    tool_input=block.get("input", {}) or {},
                    timestamp=timestamp,
                )


def _extract_text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "text":
                    parts.append(block.get("text", ""))
                elif "text" in block:
                    parts.append(str(block.get("text", "")))
        return "\n".join(p for p in parts if p)
    return ""


def _is_tool_result_only(content: Any) -> bool:
    if not isinstance(content, list):
        return False
    return all(isinstance(b, dict) and b.get("type") == "tool_result" for b in content)


def _first_text_line(content: Any) -> str:
    """Pull the first non-empty line of assistant text out of a content blocks list."""
    if isinstance(content, str):
        return _first_nonempty_line(content)
    if not isinstance(content, list):
        return ""
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") != "text":
            continue
        line = _first_nonempty_line(block.get("text", ""))
        if line:
            return line
    return ""


def _first_nonempty_line(text: str) -> str:
    for raw in text.splitlines():
        s = raw.strip()
        if s:
            return s
    return ""
