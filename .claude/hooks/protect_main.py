"""PreToolUse hook: nothing is added to main except through a pull request.

The git hooks in .githooks/ do the exact checks. This hook gives Claude an early,
clear refusal and blocks the ways around them (--no-verify, core.hooksPath).
"""

import json
import re
import subprocess
import sys

GIT = r"\bgit(?:\.exe)?\b(?:\s+-[cC]\s+\S+|\s+--?[\w-]+(?:=\S+)?)*\s+"
ARGS = r"[^;&|\n]*"


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else ""


def strip_text(command: str) -> str:
    """Drop heredoc bodies and quoted strings so commit messages are not matched."""
    command = re.sub(r"<<-?\s*(['\"]?)(\w+)\1.*?^\s*\2\s*$", " ", command, flags=re.S | re.M)
    command = re.sub(r"@(['\"])\r?\n.*?^\1@", " ", command, flags=re.S | re.M)
    return re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", " Q ", command)


def violation(raw: str) -> str | None:
    cmd = strip_text(raw)
    if re.search(r"\bgit\b", cmd) and re.search(r"core\.hookspath", raw, re.I):
        if not re.search(r"core\.hookspath\s+\.githooks\s*(?:$|[;&|\n])", raw, re.I):
            return "Changing core.hooksPath would disable the main-branch protection."
    if re.search(GIT + r"(?:commit|push|merge)\b" + ARGS + r"\s--no-verify\b", cmd) or re.search(
        GIT + r"commit\b" + ARGS + r"\s-[a-zA-Z]*n[a-zA-Z]*\b", cmd
    ):
        return "Skipping git hooks (--no-verify) is not allowed."
    if re.search(GIT + r"push\b" + ARGS + r"(?:[\s:+]|refs/heads/)(?:main|master)(?=\s|$|[;&|])", cmd):
        if git("rev-parse", "--verify", "--quiet", "refs/remotes/origin/main"):
            return "Pushing to main is not allowed."
    if re.search(GIT + r"(?:update-ref\b" + ARGS + r"refs/heads/|branch\s+(?:-f|--force)\s+)(?:main|master)\b", cmd):
        return "Moving the main branch by hand is not allowed."

    writes = re.search(GIT + r"(?:commit|cherry-pick|revert|am|merge(?!-)(?!" + ARGS + r"--ff-only))\b", cmd)
    if writes and git("symbolic-ref", "--quiet", "--short", "HEAD") in ("main", "master"):
        # Switching branch earlier in the same command is fine; the git hooks re-check.
        if not re.search(GIT + r"(?:switch|checkout)\s", cmd[: writes.start()]):
            return "You are on main."
    return None


def main() -> None:
    payload = json.load(sys.stdin)
    reason = violation(payload.get("tool_input", {}).get("command", ""))
    if reason:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": f"{reason} Nothing is added to main directly: "
                        "use a branch and open a pull request.",
                    }
                }
            )
        )


if __name__ == "__main__":
    main()
