"""Runs from .githooks/: checks a commit, its message, or a push."""

from __future__ import annotations

import io
import os
import shutil
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import check
from tools.guard import gates, leaks, publish
from tools.guard.repo import GuardError, git, listed


def _link(source: Path, link: Path) -> None:
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(source), str(link))
    else:
        link.symlink_to(source)


def _unlink(link: Path) -> None:
    if os.path.lexists(link):
        if sys.platform == "win32":
            link.rmdir()
        else:
            link.unlink()


@contextmanager
def staged_copy(root: Path) -> Iterator[Path]:
    """A temporary folder with exactly what is about to be committed."""
    folder = Path(tempfile.mkdtemp(prefix="guard-")).resolve()
    try:
        git(root, "checkout-index", "--all", "--force", f"--prefix={folder.as_posix()}/")
        if (root / ".venv").is_dir():
            _link((root / ".venv").resolve(), folder / ".venv")
        yield folder
    finally:
        # The link goes first, so that deleting the copy can never reach the real packages.
        # If that fails, this stops here and leaves the copy behind.
        _unlink(folder / ".venv")
        shutil.rmtree(folder, ignore_errors=True)


def pre_commit(root: Path) -> list[str]:
    with staged_copy(root) as copy:
        problems = gates.commit(root, copy)
        files = tuple(name for name in listed(root, staged=True) if (copy / name).is_file())
        passed = check.report(list(check.CHECKS), check.Target(root, copy, files, committing=True))
    return problems + ([] if passed else ["Some checks failed, see above."])


def commit_msg(path: str) -> list[str]:
    return leaks.find([("the commit message", Path(path).read_text(encoding="utf-8", errors="replace"))])


def main(name: str, args: list[str]) -> int:
    root = Path(__file__).resolve().parents[1]
    try:
        if name == "pre-commit":
            problems = pre_commit(root)
        elif name == "commit-msg":
            problems = commit_msg(args[0])
        elif name == "pre-push":
            problems = publish.check_push(root, args[0], sys.stdin.read().splitlines())
        else:
            problems = [f"There is no hook called {name}"]
    except (GuardError, OSError, ValueError, KeyError) as error:
        problems = [f"The check could not finish: {type(error).__name__}: {error}"]
    for problem in problems:
        print(f"BLOCKED: {problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main(sys.argv[1], sys.argv[2:]))
