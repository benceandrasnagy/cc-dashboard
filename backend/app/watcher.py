from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from pathlib import Path

from watchfiles import Change, awatch

from .parser import consume_jsonl_file
from .state import StateStore

log = logging.getLogger(__name__)

CLAUDE_HOME = Path.home() / ".claude"
PROJECTS_DIR = CLAUDE_HOME / "projects"

# Only seed sessions that were modified in the last hour at startup
SEED_WINDOW = timedelta(hours=1)


async def seed_recent_sessions(store: StateStore) -> None:
    """On startup, parse recently-modified jsonl files so the dashboard isn't empty."""
    if not PROJECTS_DIR.exists():
        log.warning("Claude projects dir not found: %s", PROJECTS_DIR)
        return
    cutoff = datetime.utcnow() - SEED_WINDOW
    cutoff_ts = cutoff.timestamp()
    count = 0
    for jsonl in PROJECTS_DIR.rglob("*.jsonl"):
        try:
            if jsonl.stat().st_mtime < cutoff_ts:
                continue
        except OSError:
            continue
        await consume_jsonl_file(jsonl, store)
        count += 1
    log.info("Seeded %d recent session files", count)


async def watch_loop(store: StateStore) -> None:
    """Continuously watch the Claude projects dir for jsonl changes."""
    if not PROJECTS_DIR.exists():
        log.warning("Watch loop: projects dir missing: %s", PROJECTS_DIR)
        return
    log.info("Watching %s for jsonl changes", PROJECTS_DIR)
    async for changes in awatch(str(PROJECTS_DIR), recursive=True, debounce=300):
        touched: set[Path] = set()
        for change, path_str in changes:
            p = Path(path_str)
            if p.suffix != ".jsonl":
                continue
            if change == Change.deleted:
                store.set_offset(str(p), 0)
                continue
            touched.add(p)
        for p in touched:
            try:
                await consume_jsonl_file(p, store)
            except Exception:
                log.exception("Failed to parse %s", p)


async def todos_refresh_loop(store: StateStore) -> None:
    """Periodically refresh todos for active sessions (todos write atomically)."""
    while True:
        try:
            await store.refresh_todos_for_active()
        except Exception:
            log.exception("todos refresh failed")
        await asyncio.sleep(2)


async def heartbeat_loop(store: StateStore) -> None:
    """Push a state snapshot every few seconds so clients stay in sync."""
    while True:
        await asyncio.sleep(3)
        try:
            await store._broadcast({"event": "tick", "data": store.snapshot()})
        except Exception:
            log.exception("heartbeat failed")
