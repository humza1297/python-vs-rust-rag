"""PreToolUse hook: milestone, tests-first, guardrail, record and pull request gates."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.guard import gates, hook  # noqa: E402


def main() -> None:
    try:
        given = hook.payload().get("tool_input", {})
        if "command" in given:
            decision = gates.command(hook.root(), str(given["command"]))
        else:
            name = given.get("file_path") or given.get("notebook_path")
            decision = gates.edit(hook.root(), str(name)) if name else ("deny", "No file was named.")
    except Exception as error:  # noqa: BLE001 - a broken guard must not let anything through
        decision = ("deny", f"The check could not finish: {error!r}")
    hook.decide(*decision)


if __name__ == "__main__":
    main()
