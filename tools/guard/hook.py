"""How the Claude hooks read their input and answer."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any


def payload() -> dict[str, Any]:
    """What Claude Code sent. It is always UTF-8, whatever Windows thinks."""
    raw = getattr(sys.stdin, "buffer", None)
    data = json.loads(raw.read().decode("utf-8") if raw else sys.stdin.read())
    return data if isinstance(data, dict) else {}


def root() -> Path:
    folder = os.environ.get("CLAUDE_PROJECT_DIR")
    return Path(folder).resolve() if folder else Path(__file__).resolve().parents[2]


def decide(decision: str, reason: str) -> None:
    """Answer a PreToolUse hook. Saying nothing means that the normal permission rules apply."""
    if decision == "allow":
        return
    answer = {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason,
    }
    print(json.dumps({"hookSpecificOutput": answer}))
