"""Which commands would add something to main without a pull request, or switch the git hooks off."""

from __future__ import annotations

import re
from pathlib import Path

from tools.guard import shell
from tools.guard.repo import MAIN, branch, commit_of, inside

REMOTE_MAIN = {f"origin/{name}" for name in MAIN}


def _short(ref: str) -> str:
    return re.sub(r"^\+?(?:refs/)?(?:heads/|remotes/)?", "", ref)


def _is_main(ref: str) -> bool:
    return _short(ref) in {*MAIN, *REMOTE_MAIN}


def _skips_hooks(action: str, args: list[str]) -> bool:
    if any(arg.startswith("--no-v") for arg in args):
        return True
    # In -nm the n skips hooks. In -mn it is part of the message.
    return action == "commit" and any(re.match(r"-[a-bd-ln-zA-BD-EG-Z]*n", arg) for arg in args)


def _changes_hooks_path(item: shell.Command, action: str, args: list[str]) -> bool:
    if any(re.match(r"GIT_CONFIG|GIT_DIR=", name) for name in item.assigned):
        return True
    named = [arg.lower() for arg in item.args if arg.lower().startswith("core.hookspath")]
    if not named or action not in ("config", "") and "-c" not in item.args:
        return False
    reads = "--get" in args or args[:1] == ["get"]
    return not (
        action == "config" and (reads or [a.lower() for a in args[-2:]] == ["core.hookspath", ".githooks"])
    )


def _moves_main(root: Path, action: str, args: list[str]) -> bool:
    """Commands that change main whatever branch is checked out."""
    plain = [arg for arg in args if not arg.startswith("-")]
    flags = [arg for arg in args if arg.startswith("-")]
    short = "".join(flag[1:] for flag in flags if not flag.startswith("--"))
    if action == "push":
        targets = [ref.rpartition(":")[2] for ref in plain[1:]]
        return any(map(_is_main, targets)) and bool(commit_of(root, "refs/remotes/origin/main"))
    if action in ("fetch", "pull"):
        return any(":" in ref and _is_main(ref.rpartition(":")[2]) for ref in plain[1:])
    if action == "branch":
        forced = set(short) & set("fMmDdC") or {"--force", "--move", "--delete", "--copy"} & set(flags)
        return bool(forced) and any(map(_is_main, plain))
    if action in ("update-ref", "symbolic-ref"):
        return any(map(_is_main, plain[:1] if action == "update-ref" else plain[1:]))
    if action in ("switch", "checkout"):
        flag = "-C" if action == "switch" else "-B"
        return any(map(_is_main, (w.text for w in shell.option([shell.Word(a) for a in args], flag))))
    return action == "remote" and plain[:1] in (["remove"], ["rm"], ["rename"]) and "origin" in plain


def _adds_to_current(action: str, args: list[str]) -> bool:
    """Commands that would add something to main while main is checked out."""
    plain = [arg for arg in args if not arg.startswith("-")]
    if action in ("commit", "cherry-pick", "revert", "am"):
        return True
    if {"--abort", "--quit"} & set(args):
        return False
    if action == "merge":
        return "--ff-only" not in args or not plain or any(ref not in REMOTE_MAIN for ref in plain)
    if action == "pull":
        return plain not in ([], ["origin"], ["origin", "main"], ["origin", "master"])
    if action == "rebase":
        return not plain or any(ref not in REMOTE_MAIN for ref in plain)
    if action == "reset":
        moves = {"--hard", "--soft", "--mixed", "--merge", "--keep"} & set(args)
        return bool(moves) and any(ref not in {*REMOTE_MAIN, "HEAD"} for ref in plain)
    return False


def violation(root: Path, text: str) -> str:
    """Why this command is not allowed, or an empty string."""
    folder, on_main = "", None
    for item in shell.parse(text):
        if item.program in ("cd", "set-location", "pushd", "sl") and item.args:
            folder = item.args[-1]
        if item.program != "git":
            continue
        action, args, place = shell.git_parts(item)
        if _changes_hooks_path(item, action, args):
            return "This would switch off the git hooks that protect main."
        if _skips_hooks(action, args):
            return "Skipping git hooks (--no-verify) is not allowed."
        if inside(root, place or ".", folder) is None:
            continue  # Another project.
        if _moves_main(root, action, args):
            return "This changes the main branch by hand."
        if action in ("switch", "checkout"):
            # Later commands run on the new branch. The git hooks check again what really happened.
            on_main = any(arg in MAIN for arg in args) and not {"-c", "-b", "-C", "-B"} & set(args)
        elif _adds_to_current(action, args):
            if on_main is None:
                on_main = branch(root) in MAIN
            if on_main:
                return "You are on main."
    return ""
