"""Decides whether something may leave this machine: pushed commits and pull request text."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from tools.guard import approvals, leaks, personal
from tools.guard.repo import MAIN, commit_of, decode, git, git_bytes, git_ok
from tools.guard.repo import branch as current_branch

RECORD, FIELD = "\x1e", "\x1f"
FORMAT = f"%x1e{'%x1f'.join(('%H', '%an', '%ae', '%cn', '%ce', '%B'))}%x1f"


@dataclass
class Content:
    """Everything a set of commits would publish."""

    texts: list[tuple[str, str]] = field(default_factory=list)  # (where, text)
    before: dict[str, str] = field(default_factory=dict)  # where -> the text it replaces
    people: list[tuple[str, str]] = field(default_factory=list)  # (where, name)


def _own_name(root: Path) -> str:
    return git(root, "config", "--get", "user.name").strip() if git_ok(root, "config", "user.name") else ""


def _blobs(root: Path, ids: Iterable[str]) -> dict[str, str]:
    wanted = sorted({i for i in ids if i.strip("0")})
    if not wanted:
        return {}
    data = git_bytes(root, "cat-file", "--batch", stdin="".join(f"{i}\n" for i in wanted).encode())
    found, at = {}, 0
    for name in wanted:
        end = data.index(b"\n", at)
        header = data[at:end].split()
        if len(header) != 3:  # A submodule: its content is not part of this project.
            at = end + 1
            continue
        size = int(header[2])
        found[name] = decode(data[end + 1 : end + 1 + size])
        at = end + size + 2
    return found


def _unquote(name: str) -> str:
    """Undo git's quoting of unusual file names."""
    if not name.startswith('"'):
        return name
    return re.sub(
        r"\\([0-7]{3}|.)",
        lambda m: chr(int(m[1], 8)) if len(m[1]) == 3 else {"n": "\n", "t": "\t"}.get(m[1], m[1]),
        name[1:-1],
    )


def collect(root: Path, commits: list[str]) -> Content:
    """Read the messages, people, file names and changed files of these commits."""
    content = Content()
    if not commits:
        return content
    log = git(
        root,
        *("-c", "core.quotePath=false", "log", "--no-walk=unsorted", "--stdin", "--root", "-c", "--raw"),
        *(
            "--no-abbrev",
            "--no-renames",
            "--no-color",
            "--no-ext-diff",
            "--encoding=UTF-8",
            f"--format={FORMAT}",
        ),
        stdin="\n".join(commits) + "\n",
    )
    changed: list[tuple[str, list[str], str]] = []  # (where, old blobs, new blob)
    for record in log.split(RECORD)[1:]:
        commit, author, author_email, committer, committer_email, message, files = record.split(FIELD)
        where = f"commit {commit[:8]}"
        content.people += [(f"{where} (author)", author), (f"{where} (committer)", committer)]
        content.texts.append((f"{where} (author)", author_email))
        content.texts.append((f"{where} (committer)", committer_email))
        content.texts.append((f"{where} (message)", message))
        for line in files.splitlines():
            if not line.startswith(":"):
                continue
            parents = len(line) - len(line.lstrip(":"))
            details, _, name = line.partition("\t")
            ids = details.lstrip(":").split()[parents + 1 : 2 * parents + 2]
            place = f"{_unquote(name)} in {where}"
            if ids[-1].strip("0"):
                changed.append((place, ids[:-1], ids[-1]))
                content.texts.append((f"the name of {place}", _unquote(name)))
    blobs = _blobs(root, {i for _, old, new in changed for i in (*old, new)})
    for place, old, new in changed:
        if new in blobs:
            content.texts.append((place, blobs[new]))
            content.before[place] = "\n".join(blobs.get(i, "") for i in old)
    return content


def _personal(root: Path, content: Content) -> dict[str, tuple[str, str, str]]:
    """Item ID -> (value, kind, first place). Data a file already contained does not count again."""
    own = _own_name(root)
    items: dict[str, tuple[str, str, str]] = {}
    for where, text in content.texts:
        found = personal.find(text, own)
        known = personal.find(content.before.get(where, ""), own) if found else {}
        for value, kind in found.items():
            if value not in known:
                items.setdefault(approvals.item_id(root, value), (value, kind, where))
    for where, name in content.people:
        if personal.is_private_name(name):
            items.setdefault(approvals.item_id(root, name), (name, "name", where))
    return items


def _is_approved(root: Path, item: str, branch: str) -> bool:
    """An approval covers one branch, and ends once the item has reached main through a merge."""
    record = approvals.publish_record(root, item, branch)
    if not record:
        return False
    base, main = str(record["base"]), commit_of(root, "refs/remotes/origin/main")
    if main and main != base:
        # Without a base, main did not exist yet. Its first commit was pushed, not merged.
        since = [f"^{base}"] if commit_of(root, base) else ["--min-parents=1"]
        merged = collect(root, git(root, "rev-list", main, *since).split())
        if item in _personal(root, merged):
            approvals.end_publish_record(root, item, branch)
            return False
    return True


def _refusals(root: Path, content: Content, branch: str) -> list[str]:
    problems = leaks.find(content.texts)
    if problems:
        problems.append("Remove every secret from the history and replace it. Secrets cannot be approved.")
    private = {
        item: details
        for item, details in _personal(root, content).items()
        if not _is_approved(root, item, branch)
    }
    problems += [f'{item}: {kind} "{value}" in {where}' for item, (value, kind, where) in private.items()]
    if private:
        problems.append(
            f"Remove the personal data, or ask the user. Only the user can allow an item for {branch}, "
            'by typing "I approve publishing" followed by its ID, as a message of its own.'
        )
    return problems


def check_text(root: Path, texts: list[str], branch: str) -> list[str]:
    """Problems with text that is about to be published in a pull request."""
    return _refusals(root, Content(texts=[("the text", text) for text in texts]), branch)


def check_push(root: Path, remote: str, lines: list[str]) -> list[str]:
    """Problems with a push. Each line is what git gives the pre-push hook for one ref."""
    problems: list[str] = []
    for line in lines:
        _, local, target, theirs = line.split()
        kind, _, name = target.removeprefix("refs/").partition("/")
        if kind == "heads" and name in MAIN and theirs.strip("0"):
            return [f"Nothing is pushed to {name} directly. Push a branch and open a pull request."]
        if not local.strip("0"):
            continue  # Deleting a branch or tag publishes nothing.
        content = Content(texts=[("the branch or tag name", name)])
        if commit_of(root, local):
            known = [f"^{theirs}"] if theirs.strip("0") and commit_of(root, theirs) else []
            commits = git(
                root, "rev-list", commit_of(root, local), *known, "--not", f"--remotes={remote}"
            ).split()
            pushed = collect(root, commits)
            content.texts += pushed.texts
            content.before, content.people = pushed.before, content.people + pushed.people
        owner = name
        if kind == "heads" and name in MAIN and not commit_of(root, "refs/remotes/origin/main"):
            owner = current_branch(root) or name  # The first push that creates main belongs to the setup.
        problems += _refusals(root, content, owner)
        if kind == "heads" and approvals.has_pr(root, name):
            missing = approvals.missing_reviews(root, local)
            if missing:
                problems.append(
                    f"{name} has a pull request, and {', '.join(missing)} did not pass this commit."
                )
    return problems
