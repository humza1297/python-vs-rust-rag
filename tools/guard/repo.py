"""Small helpers for reading the git project."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

MAIN = ("main", "master")
# Changing any of these changes the guardrails themselves.
GUARD_FOLDERS = (".claude", ".githooks", ".github/workflows", "tools")
GUARD_FILES = (".gitleaks.toml", ".gitleaksignore", "tests/conftest.py", "pyproject.toml")


class GuardError(Exception):
    """A guardrail could not do its work, so the action must not go ahead."""


def git(root: Path, *args: str, stdin: str | None = None) -> str:
    """Run git and return its output. Raises GuardError when git fails."""
    done = _git(root, args, stdin.encode() if stdin is not None else None)
    if done.returncode != 0:
        raise GuardError(f"git {args[0]} failed: {done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout.decode("utf-8", "replace")


def git_ok(root: Path, *args: str) -> bool:
    return _git(root, args, None).returncode == 0


def git_bytes(root: Path, *args: str, stdin: bytes) -> bytes:
    done = _git(root, args, stdin)
    if done.returncode != 0:
        raise GuardError(f"git {args[0]} failed: {done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout


def _git(root: Path, args: tuple[str, ...], stdin: bytes | None) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, check=False, input=stdin or b"")
    except OSError as error:
        raise GuardError(f"git could not be started: {error}") from error


def commit_of(root: Path, ref: str) -> str:
    """The commit a ref points to, or an empty string."""
    done = _git(root, ("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"), None)
    return done.stdout.decode().strip() if done.returncode == 0 else ""


def git_folder(root: Path) -> Path:
    """The shared .git folder, also when the project is a linked worktree."""
    folder = root / ".git"
    return (
        folder if folder.is_dir() else (root / git(root, "rev-parse", "--git-common-dir").strip()).resolve()
    )


def branch(root: Path) -> str:
    """The current branch, or an empty string when no branch is checked out."""
    done = _git(root, ("symbolic-ref", "--quiet", "--short", "HEAD"), None)
    return done.stdout.decode("utf-8", "replace").strip() if done.returncode == 0 else ""


def is_clean(root: Path) -> bool:
    return not git(root, "status", "--porcelain").strip()


def listed(root: Path, *paths: str, staged: bool = False) -> list[str]:
    """Files git knows about. Without `staged`, new files that are not ignored count too."""
    kinds = ["-c"] if staged else ["-c", "-o", "--exclude-standard"]
    names = set(git(root, "ls-files", "-z", *kinds, "--", *paths).split("\0")) - {""}
    return sorted(name for name in names if staged or (root / name).is_file())


def decode(data: bytes) -> str:
    """Turn file content into text, whatever encoding Windows tools used."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    return data.removeprefix(b"\xef\xbb\xbf").replace(b"\0", b"").decode("utf-8", "replace")


def inside(root: Path, name: str, folder: str = "") -> str | None:
    """Path relative to the project in lower case with forward slashes, or None if it is outside."""
    drive = re.match(r"^/([a-zA-Z])/", name)
    name = f"{drive[1]}:/{name[3:]}" if drive and os.name == "nt" else name.replace("\\", "/")
    full = os.path.normpath(os.path.join(root, folder, name))  # noqa: PTH118
    try:
        relative = os.path.relpath(full, root)
    except ValueError:  # Another drive.
        return None
    relative = relative.replace("\\", "/").casefold()
    return None if relative == ".." or relative.startswith("../") else relative


def is_guard(path: str) -> bool:
    return path in GUARD_FILES or any(path == f or path.startswith(f + "/") for f in GUARD_FOLDERS)
