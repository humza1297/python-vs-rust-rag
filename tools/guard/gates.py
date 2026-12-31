"""What Claude may do right now: allow, ask the user, or deny."""

from __future__ import annotations

import re
from pathlib import Path

from tools.guard import approvals, milestones, publish, shell
from tools.guard.repo import (
    GUARD_FILES,
    GUARD_FOLDERS,
    MAIN,
    branch,
    commit_of,
    git,
    inside,
    is_clean,
    is_guard,
    listed,
)

Decision = tuple[str, str]  # ("allow", "ask" or "deny", reason)
ALLOW: Decision = ("allow", "")
READERS = {
    "cat",
    "type",
    "get-content",
    "gc",
    "head",
    "tail",
    "less",
    "more",
    "ls",
    "dir",
    "get-childitem",
    "gci",
    "grep",
    "rg",
    "findstr",
    "select-string",
    "stat",
    "wc",
    "test",
    "file",
    "diff",
    "cmp",
    "cd",
    "set-location",
    "pushd",
    "echo",
    "printf",
    "write-output",
    "write-host",
}
REMOVERS = {
    "rm",
    "del",
    "erase",
    "remove-item",
    "ri",
    "rmdir",
    "rd",
    "unlink",
    "truncate",
    "touch",
    "chmod",
    "tee",
    "tee-object",
    "set-content",
    "sc",
    "add-content",
    "ac",
    "out-file",
    "clear-content",
    "clc",
    "new-item",
    "ni",
    "mkdir",
    "rename-item",
    "rni",
    "ren",
    "rename",
}
COPIERS = {
    "cp",
    "mv",
    "copy",
    "move",
    "copy-item",
    "cpi",
    "move-item",
    "mi",
    "install",
    "ln",
    "rsync",
    "robocopy",
    "xcopy",
}
INTERPRETERS = {"python", "node", "deno", "bun", "perl", "ruby", "bash", "sh", "pwsh", "powershell"}
WRITES_FILES = (
    r"open\s*\([^)]*,\s*(?:mode\s*=\s*)?['\"][rbt]*[wax+]|write_text|write_bytes|writeFile|WriteAll|appendFile"
    r"|unlink|rmtree|os\.(?:remove|rename|replace)|shutil\.|\.(?:rename|touch)\("
)
CLAUDE_COMMANDS = {"--version", "-v", "--help", "-h", "mcp", "doctor", "update", "config", "plugin"}


def _worst(decisions: list[Decision]) -> Decision:
    return min(decisions, key=lambda d: ("deny", "ask", "allow").index(d[0]), default=ALLOW)


# --- Files -----------------------------------------------------------------------------------


def _is_document(path: str) -> bool:
    return path.endswith(".md") and not path.startswith("tests/")


def missing_step(root: Path, path: str, repo: Path | None = None) -> str:
    """Why this file may not be changed yet, or an empty string.

    `repo` is set when `root` is an exported copy of what is staged for a commit.
    """
    project = repo or root
    if _is_document(path) or approvals.is_setup(project):
        return ""
    number = milestones.current(branch(project))
    if number is None:
        return "This branch belongs to no milestone. Use a branch such as feat/m2-python-rag."
    text = milestones.read(root, number)
    if not approvals.is_accepted(project, number, text):
        return (
            f"The user has not accepted milestone {number} as it is now written. They must type "
            f'"Accept milestone {number}" and explain it in their own words. Use the milestone-start skill.'
        )
    if path.startswith("tests/"):
        return ""
    tests = milestones.tested(root, listed(project, "tests", staged=repo is not None))
    missing = milestones.unproved(text, tests)
    if missing:
        return "Write the tests first. " + "; ".join(missing)
    if not approvals.tests_reviewed(project, milestones.fingerprint(root, number, repo)):
        return f"test-reviewer has not passed the current tests and requirements of milestone {number}."
    return ""


def edit(root: Path, name: str) -> Decision:
    """May Claude write this file?"""
    path = inside(root, name)
    if path is None:
        return ALLOW
    if path == ".git" or path.startswith(".git/"):
        return "deny", "Claude may not change git's own files, which include the user's approval records."
    if is_guard(path):
        if approvals.is_setup(root):
            return ALLOW
        return "ask", f"{path} is one of the project's guardrails. Changing it needs the user's OK."
    reason = missing_step(root, path)
    return ("deny", reason) if reason else ALLOW


# --- Commands --------------------------------------------------------------------------------


def _targets(command: shell.Command) -> list[str]:
    """Files this command would change."""
    program, args = command.program, command.args
    plain = [a for a in args if not a.startswith("-")]
    found = list(command.writes)
    if program in REMOVERS:
        found += plain
    elif program in COPIERS:
        given = [w.text for w in shell.option(command.words, "-t", "--target-directory", "-Destination")]
        found += [*given, *(plain if program in ("mv", "move", "move-item", "mi") else plain[-1:])]
    elif program in ("sed", "perl") and any(re.match(r"-[a-zA-Z]*i|--in-place", a) for a in args):
        found += plain
    elif program == "ruff" or args[:2] == ["-m", "ruff"]:
        if "--fix" in args or ("format" in args and not {"--check", "--diff"} & set(args)):
            found += plain
    elif program in ("curl", "wget", "invoke-webrequest", "iwr"):
        found += [w.text for w in shell.option(command.words, "-o", "-O", "--output", "-OutFile")]
    elif program == "git":
        at = next((n for n, a in enumerate(args) if a in ("checkout", "restore", "rm", "mv")), None)
        found += [a for a in args[at + 1 :] if not a.startswith("-")] if at is not None else []
    return found


def _code(command: shell.Command) -> str:
    """Program text given on the command line or through a heredoc."""
    if command.program in INTERPRETERS or "::" in (command.words[0].text if command.words else ""):
        return "\n".join([*command.args, command.stdin])
    return ""


def _is_fake_user(command: shell.Command) -> bool:
    """Starting another Claude, or a recorder, could forge a message from the user."""
    program, args = command.program, command.args
    if program in ("npx", "bunx", "pnpm", "npm", "yarn"):
        at = next((n for n, a in enumerate(args) if "claude-code" in a.lower()), None)
        if at is None:
            return False
        program, args = "claude", args[at + 1 :]
    if program in ("claude", "claude-code"):
        return not args or args[0] not in CLAUDE_COMMANDS or bool({"-p", "--print"} & set(args))
    recorder = r"record_(?:prompt|review)(?:\.py)?$"
    if re.search(recorder, command.words[0].text if command.words else "", re.I):
        return True
    return program in INTERPRETERS and any(re.search(recorder, a, re.I) for a in args[:3])


def _records(root: Path, folder: str, command: shell.Command) -> bool:
    """True if the command could change the approval records."""
    code = _code(command)
    imports = r"\bguard\b.*\bapprovals\b"
    if re.search(r"\.git[\\/]+approvals", code, re.I) or re.search(imports, code):
        return True
    reads = command.program in READERS | {"git", "gh"}
    words = _targets(command) if reads else [*command.args, *command.writes]
    paths = [inside(root, word, folder) or "" for word in words]
    return any(p == ".git/approvals" or p.startswith(".git/approvals/") for p in paths) or (
        command.program in REMOVERS | COPIERS and ".git" in paths
    )


def _applies_patch(root: Path, folder: str, command: shell.Command) -> bool:
    """True for commands that bring in changes without naming the files. They can reach the whole project."""
    if command.program == "patch":
        return inside(root, ".", folder) is not None
    action, rest, place = shell.git_parts(command) if command.program == "git" else ("", [], "")
    looks = {"--check", "--stat", "--numstat", "--summary"} & set(rest)
    applies = action in ("apply", "am") and not looks
    applies = applies or (action == "stash" and rest[:1] in (["pop"], ["apply"]))
    return applies and inside(root, place or ".", folder) is not None


def _guards(root: Path, folder: str, command: shell.Command) -> bool:
    """True if the command would change a guardrail."""
    if _applies_patch(root, folder, command):
        return True
    everything = command.program in ("rm", "remove-item", "git")
    for word in _targets(command):
        path = inside(root, word, folder)
        if path is not None and (is_guard(path) or (path == "." and everything)):
            return True
    code = _code(command).replace("\\", "/")
    names = "|".join(re.escape(name) for name in (*(f + "/" for f in GUARD_FOLDERS), *GUARD_FILES))
    named = re.search(rf"(?<![\w/-])(?:\./)?(?:{names})", code, re.I)
    return bool(named and re.search(WRITES_FILES, code))


def _sets_hooks(command: shell.Command) -> bool:
    return command.program == "git" and [a.lower() for a in command.args[-2:]] == [
        "core.hookspath",
        ".githooks",
    ]


def command(root: Path, text: str) -> Decision:
    """May Claude run this Bash or PowerShell command?"""
    commands = shell.parse(text)
    decisions: list[Decision] = []
    folder, hooks_on = "", False
    for item in commands:
        if item.program in ("cd", "set-location", "pushd", "sl") and item.args:
            place = inside(root, item.args[-1], folder)
            folder = place if place is not None else str(root.parent)
        if _is_fake_user(item):
            decisions.append(("deny", "Only the user's own typed message can approve something."))
        if _records(root, folder, item):
            decisions.append(("deny", "Claude may not change the user's approval records."))
        if _guards(root, folder, item) and not approvals.is_setup(root):
            decisions.append(
                ("ask", "This changes one of the project's guardrails, which needs the user's OK.")
            )
        hooks_on = hooks_on or _sets_hooks(item)
        publishes = item.program == "git" and shell.git_parts(item)[0] in ("commit", "push")
        if publishes and not hooks_on and not approvals.hooks_are_on(root):
            decisions.append(("deny", "Switch the git hooks on first: git config core.hooksPath .githooks"))
        if item.program == "gh":
            decisions.append(_github(root, item, alone=len(commands) == 1))
    return _worst(decisions)


# --- GitHub ----------------------------------------------------------------------------------


def _file_text(root: Path, item: shell.Command, word: shell.Word) -> str | None:
    if word.text == "-":
        return item.stdin or None
    path = root / re.sub(r"^/([a-zA-Z])/", r"\1:/", word.text)
    try:
        return None if word.unclear else path.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None


def _published(root: Path, item: shell.Command, is_api: bool) -> tuple[list[str], bool, bool]:
    """Text this gh command would publish, whether all of it can be read, and whether a file is used."""
    words = item.words
    plain = ["-t", "--title", "-b", "--body", "-n", "--notes", "-d", "--description", "-s", "--subject"]
    if is_api:
        values = shell.option(words, "-f", "--raw-field")
        files = shell.option(words, "--input")
        for field in shell.option(words, "-F", "--field"):
            name, _, value = field.text.partition("=")
            if value.startswith("@"):
                files.append(shell.Word(value[1:], field.unclear))
            else:
                values.append(shell.Word(f"{name}={value}", field.unclear))
    else:
        values = shell.option(words, *plain)
        files = shell.option(words, "-F", "--body-file", "--notes-file")
    contents = [_file_text(root, item, word) for word in files]
    readable = not any(word.unclear for word in values) and None not in contents
    return [w.text for w in values] + [c for c in contents if c is not None], readable, bool(files)


def _open_pr(root: Path, item: shell.Command, alone: bool) -> str:
    """Why a pull request may not be opened yet, or an empty string."""
    name, head = branch(root), commit_of(root, "HEAD")
    if not alone:
        return "Run gh pr create on its own, so that what was checked is what gets published."
    if not name or name in MAIN:
        return "Open a pull request from a milestone branch."
    if any(word.text != name for word in shell.option(item.words, "-H", "--head")):
        return f"Only the current branch, {name}, was reviewed."
    if not is_clean(root):
        return "Commit or remove every change first, so that the reviewed commit is what gets published."
    unfinished = milestones.unfinished(root, listed(root, "tests", staged=True))
    if unfinished:
        return "Some tests are not finished: " + "; ".join(unfinished)
    missing = approvals.missing_reviews(root, head)
    if missing:
        return f"These agents have not passed commit {head[:8]}: {', '.join(missing)}. Use checkpoint-review."
    pushed = commit_of(root, f"refs/remotes/origin/{name}")
    if pushed and pushed != head:
        return "GitHub has a different commit than the one that was reviewed. Push first."
    return ""


def _api(item: shell.Command, texts: list[str]) -> Decision:
    """Direct calls to GitHub's API, which could get around gh pr create and the user's merge."""
    everything = " ".join([*item.args, *texts])
    methods = [word.text.upper() for word in shell.option(item.words, "-X", "--method")]
    writes = methods[-1] not in ("GET", "HEAD") if methods else bool(texts)
    if "createPullRequest" in everything or (writes and re.search(r"/pulls/?(?:\s|$)", everything)):
        return "deny", "Use gh pr create, which checks the reviews first."
    if re.search(r"mergePullRequest|enablePullRequestAutoMerge|/pulls/\d+/merge", everything):
        return "ask", "The user merges pull requests."
    if writes and not re.search(r"/(?:pulls|issues)/", everything):
        return "ask", "This changes the GitHub project directly."
    return ALLOW


def _github(root: Path, item: shell.Command, alone: bool) -> Decision:
    args = item.args
    words = [
        a
        for n, a in enumerate(args)
        if not a.startswith("-") and (n == 0 or args[n - 1] not in ("-R", "--repo"))
    ]
    group, action = (*words, "", "")[:2]
    texts, readable, uses_file = _published(root, item, group == "api")
    decisions: list[Decision] = []
    if group == "api":
        decisions.append(_api(item, texts))
    if (group, action) == ("pr", "merge"):
        decisions.append(("ask", "The user merges pull requests."))
    if group == "gist" and action in ("create", "edit"):
        decisions.append(("ask", "This publishes files outside a pull request."))
    creates = group == "pr" and action in ("create", "new")
    reason = _open_pr(root, item, alone) if creates else ""
    if reason:
        decisions.append(("deny", reason))
    if not readable or (uses_file and not alone):
        decisions.append(
            ("deny", "Write the text out in full, or in a file that already exists, so it can be checked.")
        )
    if texts and _worst(decisions)[0] != "deny":
        problems = publish.check_text(root, texts, branch(root))
        if problems:
            decisions.append(("deny", "\n".join(problems)))
    result = _worst(decisions)
    if creates and result == ALLOW:
        approvals.pr_opened(root, branch(root))
    return result


# --- Commits ---------------------------------------------------------------------------------


def commit(repo: Path, export: Path) -> list[str]:
    """Why the staged files may not be committed yet."""
    if approvals.is_setup(repo):
        return []
    changed = git(repo, "diff", "--cached", "--name-only", "-z").split("\0")
    if commit_of(repo, "MERGE_HEAD"):  # What the other side of a merge already has is not new.
        theirs = git(repo, "diff", "--cached", "--name-only", "-z", "MERGE_HEAD").split("\0")
        changed = [name for name in changed if name in theirs]
    reasons: dict[str, str] = {}
    for name in filter(None, changed):
        reason = missing_step(export, name.casefold(), repo)
        if reason:
            reasons.setdefault(reason, name)
    return [f"{name}: {reason}" for reason, name in reasons.items()]
