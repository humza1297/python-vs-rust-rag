"""PreToolUse hook: nothing is added to main except through a pull request.

The git hooks in .githooks/ do the exact checks. This one gives Claude an early, clear refusal.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.guard import hook, main_branch  # noqa: E402


def main() -> None:
    try:
        text = str(hook.payload().get("tool_input", {}).get("command", ""))
        reason = main_branch.violation(hook.root(), text)
    except Exception as error:  # noqa: BLE001 - a broken guard must not let anything through
        reason = f"The check could not finish: {error!r}."
    if reason:
        hook.decide(
            "deny", f"{reason} Nothing is added to main directly: use a branch and open a pull request."
        )


if __name__ == "__main__":
    main()
