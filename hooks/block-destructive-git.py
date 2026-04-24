#!/usr/bin/env python3
"""PreToolUse hook: block destructive git/gh operations.

Reads the Claude Code hook JSON from stdin. If the tool is Bash and the command
matches any banned pattern, exits 2 with a clear message on stderr — Claude Code
treats non-zero exit as a block.

Rationale: these operations can silently destroy work (force-push, reset --hard,
--theirs/--ours merge, filter-branch, delete-branch on PR merge). We ban them
globally; anyone who legitimately needs one can run it in a plain terminal.
"""
from __future__ import annotations

import json
import re
import sys


def main() -> int:
    try:
        evt = json.loads(sys.stdin.read() or "{}")
    except Exception:
        return 0

    if evt.get("tool_name") != "Bash":
        return 0

    cmd = ((evt.get("tool_input") or {}).get("command") or "").strip()
    if not cmd:
        return 0

    patterns: list[tuple[str, str]] = [
        (r"git\s+push\s+[^|&;]*(?:--force\b|--force-with-lease\b|(?:^|\s)-f(?:\s|$))",
         "git push --force / --force-with-lease"),
        (r"git\s+reset\s+--hard\b", "git reset --hard"),
        (r"git\s+clean\s+-[a-z]*f", "git clean -f"),
        (r"git\s+branch\s+-D\b", "git branch -D (force delete)"),
        (r"git\s+checkout\s+--(theirs|ours)\b", "git checkout --theirs / --ours"),
        (r"(?:^|\s)(?:-X|--strategy-option[= ])(?:theirs|ours)\b", "merge -X theirs / -X ours"),
        (r"(?:^|\s)(?:-s|--strategy[= ])(?:theirs|ours)\b", "merge -s theirs / -s ours"),
        (r"git\s+(?:filter-branch|filter-repo)\b", "git history rewrite (filter-branch/filter-repo)"),
        (r"gh\s+pr\s+merge\s+[^|&;]*(?:--delete-branch\b|(?:^|\s)-d(?:\s|$))",
         "gh pr merge --delete-branch (feature branches must be preserved)"),
        (r"git\s+commit\s+[^|&;]*--amend\b[^|&;]*&&\s*git\s+push",
         "git commit --amend + push (history rewrite on pushed commit)"),
    ]

    for pattern, label in patterns:
        if re.search(pattern, cmd):
            sys.stderr.write(
                "BLOCKED by cc-dashboard/block-destructive-git: "
                f"{label}\n"
                "Policy: destructive git/gh operations are forbidden to prevent code loss.\n"
                f"Command: {cmd[:300]}\n"
            )
            return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
