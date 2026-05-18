"""Agent control primitives — tmux send-keys + signal-based kill.

All shell-out happens here so the endpoints stay free of subprocess plumbing
and the validation lives in one place.

Safety contract:
- pane specs are validated against `_PANE_RE`; anything weird is rejected
  before reaching the shell.
- PIDs must match what the dashboard recorded for the session (passed in
  by the caller) — we never trust a free-floating int from the client.
- All `subprocess.run` calls use `shell=False` with an argv list; user text
  is passed as a single positional argument to `tmux send-keys`, not
  interpolated into a command string.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import signal
import subprocess
from dataclasses import dataclass

log = logging.getLogger(__name__)

# %42, %1, or session:window.pane (e.g. "main:1.0"). Both forms are what
# `tmux list-panes -F '#{pane_id}'` and `$TMUX_PANE` produce.
_PANE_RE = re.compile(r"^(%\d{1,8}|[\w.-]{1,64}:\d{1,4}\.\d{1,4})$")

# Default tmux command — override via $TMUX_CMD for test rigs.
_TMUX = shutil.which("tmux") or "tmux"


class ControlError(Exception):
    """Raised when a control action cannot be performed safely."""


@dataclass(frozen=True)
class CommandResult:
    ok: bool
    detail: str = ""


def _validate_pane(pane: str | None) -> str:
    if not pane:
        raise ControlError("agent has no tmux_pane recorded; control disabled")
    if not _PANE_RE.match(pane):
        raise ControlError(f"refusing unsafe pane spec: {pane!r}")
    return pane


def _tmux_env(socket: str | None) -> dict[str, str]:
    env = os.environ.copy()
    # If the agent reported a $TMUX socket path, prefer it so we talk to the
    # right tmux server. Format is "<socket>,<pid>,<session>" — we want the path.
    if socket:
        sock_path = socket.split(",", 1)[0]
        if sock_path:
            env["TMUX"] = socket
            # Also propagate via -S below if needed; tmux honors $TMUX directly.
            env.setdefault("TMUX_SOCKET", sock_path)
    return env


def _run_tmux(args: list[str], *, socket: str | None) -> CommandResult:
    cmd = [_TMUX, *args]
    try:
        proc = subprocess.run(
            cmd,
            env=_tmux_env(socket),
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except FileNotFoundError:
        return CommandResult(False, "tmux binary not found on PATH")
    except subprocess.TimeoutExpired:
        return CommandResult(False, "tmux command timed out")
    if proc.returncode != 0:
        return CommandResult(False, (proc.stderr or proc.stdout).strip()[:200])
    return CommandResult(True, (proc.stdout or "").strip()[:200])


# ---------------------------------------------------------------- send-keys


def send_text(pane: str | None, socket: str | None, text: str, *, submit: bool) -> CommandResult:
    """Type `text` into the target pane. If `submit`, also press Enter."""
    pane = _validate_pane(pane)
    # `-l` disables key-name interpretation, so user text is treated as literal
    # characters — no risk of "C-c" or similar being parsed as a control key.
    res = _run_tmux(["send-keys", "-t", pane, "-l", text], socket=socket)
    if not res.ok:
        return res
    if submit:
        return _run_tmux(["send-keys", "-t", pane, "Enter"], socket=socket)
    return res


def send_key(pane: str | None, socket: str | None, key: str) -> CommandResult:
    """Send a named key (Enter, Escape, C-c, ...). Caller picks the key — not
    the user — so it does not need the literal-mode guard."""
    pane = _validate_pane(pane)
    return _run_tmux(["send-keys", "-t", pane, key], socket=socket)


def interrupt(pane: str | None, socket: str | None) -> CommandResult:
    """Pause = Escape. In the Claude TUI this aborts the in-flight generation
    and returns to the prompt buffer; safer than C-c which can kill the CLI."""
    return send_key(pane, socket, "Escape")


def press_enter(pane: str | None, socket: str | None) -> CommandResult:
    """Resume nudge / recovery — a single Enter. Matches the watchdog pattern
    from feedback_dev_continue_prompt_hang.md."""
    return send_key(pane, socket, "Enter")


# ---------------------------------------------------------------- kill


def kill_pid(expected_pid: int | None, *, force: bool = False) -> CommandResult:
    """SIGTERM (or SIGKILL with force=True) the recorded PID.

    `expected_pid` is the value the dashboard stored from the hook — we don't
    take a PID from the client. If None, control is unavailable.
    """
    if not expected_pid or expected_pid <= 1:
        return CommandResult(False, "no PID recorded for this agent")
    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        os.kill(expected_pid, sig)
    except ProcessLookupError:
        return CommandResult(False, f"process {expected_pid} not found (already exited?)")
    except PermissionError:
        return CommandResult(False, f"not permitted to signal PID {expected_pid}")
    return CommandResult(True, f"sent {sig.name} to {expected_pid}")
