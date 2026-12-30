"""SubagentStart and SubagentStop hook: records each review agent's verdict and what it looked at."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.guard import approvals, hook  # noqa: E402


def main() -> None:
    given = hook.payload()
    agent, run = str(given.get("agent_type", "")), str(given.get("agent_id", ""))
    if agent not in approvals.VERDICTS:
        return
    if given.get("hook_event_name") == "SubagentStart":
        approvals.review_started(hook.root(), agent, run)
    elif given.get("hook_event_name") == "SubagentStop":
        approvals.review_finished(hook.root(), agent, run, str(given.get("last_assistant_message") or ""))


if __name__ == "__main__":
    main()
