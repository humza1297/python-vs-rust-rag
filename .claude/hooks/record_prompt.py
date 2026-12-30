"""UserPromptSubmit hook: records what the user accepts or approves in their own typed message."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.guard import approvals, hook  # noqa: E402


def main() -> None:
    for note in approvals.record_message(hook.root(), str(hook.payload().get("prompt", ""))):
        print(note)


if __name__ == "__main__":
    main()
