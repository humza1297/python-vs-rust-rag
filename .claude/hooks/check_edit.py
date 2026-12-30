"""PostToolUse hook: format, lint and type problems are reported right after an edit."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools import check  # noqa: E402
from tools.guard import hook, repo  # noqa: E402


def main() -> None:
    root = hook.root()
    path = Path(str(hook.payload().get("tool_input", {}).get("file_path", "")))
    path = path if path.is_absolute() else root / path
    if not path.is_file() or repo.inside(root, str(path)) is None:
        return
    target = check.Target(root, root, (path.resolve().relative_to(root).as_posix(),))
    problems = [p for name in ("format", "lint", "types") for p in check.attempt(name, target)]
    if problems:
        print(
            json.dumps({"decision": "block", "reason": "Fix this before going on:\n" + "\n".join(problems)})
        )


if __name__ == "__main__":
    main()
