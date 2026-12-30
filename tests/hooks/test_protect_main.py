"""M0-R1: nothing reaches main from this machine except through a pull request."""

from __future__ import annotations

import json

import pytest

from tests.conftest import ROOT, Project

pytestmark = pytest.mark.requirement("M0-R1")

BLOCKED_ANYWHERE = [
    "git push origin main",
    "git push origin HEAD:main",
    "git push -f origin main",
    "git push origin +HEAD:refs/heads/main",
    "git push --no-verify",
    "git commit --no-verify -m x",
    "git commit -nm x",
    "git config core.hooksPath /dev/null",
    "git -c core.hooksPath=/dev/null commit -m x",
    "git config --unset core.hooksPath",
    "git branch -f main HEAD",
    "git update-ref refs/heads/main HEAD",
    "git branch -M feat/x main",
    "git branch -D main",
    "git switch -C main feat/x",
    "git checkout -B main feat/x",
    "git update-ref -d refs/remotes/origin/main",
    "git branch -dr origin/main",
    "git remote remove origin",
]
ALLOWED_ANYWHERE = [
    "git config core.hooksPath .githooks",
    "git push -u origin feat/m1-main-fix",
    "git push origin feat/main",
    "git diff main...HEAD",
    "git status",
    "git log --grep commit",
    "gh pr create --base main",
    "git commit -F - <<'EOF'\ndo not git push origin main --no-verify\nEOF",
]
BLOCKED_ON_MAIN = [
    "git commit -m x",
    'git add . && git commit -m "a b"',
    "git merge feat",
    "git cherry-pick abc",
    "git revert abc",
    "git -C . commit -m x",
    "git merge --ff-only feat/x",
    "git merge --ff-only feat/x origin/main",
    "git pull origin feat/x",
    "git pull . feat/x",
    "git reset --hard feat/x",
    "git rebase feat/x",
]
ALLOWED_ON_MAIN = [
    "git switch -c b && git commit -m x",
    "git merge --ff-only origin/main",
    "git pull",
    "git pull --ff-only origin main",
    "git reset --hard",
    "git reset --hard origin/main",
    "git merge-base a b",
]


def decide(project: Project, command: str) -> str:
    return project.tool("protect_main.py", "Bash", command=command)


@pytest.mark.parametrize("branch", ["main", "feat/m9-example"])
def test_claude_commands_on_any_branch(project: Project, branch: str) -> None:
    project.must("switch", "-q", branch)
    allowed = [c for c in ALLOWED_ANYWHERE if not (branch == "main" and c.startswith("git commit"))]
    assert {c: decide(project, c) for c in BLOCKED_ANYWHERE} == dict.fromkeys(BLOCKED_ANYWHERE, "deny")
    assert {c: decide(project, c) for c in allowed} == dict.fromkeys(allowed, "allow")


def test_claude_commands_that_depend_on_the_branch(project: Project) -> None:
    normal = ['git commit -m "never git push origin main"', "git merge main", "git push -u origin HEAD"]
    assert {c: decide(project, c) for c in normal} == dict.fromkeys(normal, "allow")
    project.must("switch", "-q", "main")
    assert {c: decide(project, c) for c in BLOCKED_ON_MAIN} == dict.fromkeys(BLOCKED_ON_MAIN, "deny")
    assert {c: decide(project, c) for c in ALLOWED_ON_MAIN} == dict.fromkeys(ALLOWED_ON_MAIN, "allow")


def test_git_itself_refuses_commits_and_merges_on_main(project: Project) -> None:
    project.write("notes.md", "work\n")
    project.save("work on a branch")
    project.must("switch", "-q", "main")
    before = project.must("rev-parse", "main")
    commit = project.git("commit", "--allow-empty", "-m", "direct")
    assert commit.code != 0 and "pull request" in commit.out
    assert project.git("merge", "--no-ff", "-m", "direct", "feat/m9-example").code != 0
    assert project.must("rev-parse", "main") == before


def test_git_itself_refuses_every_other_way_to_move_main(project: Project) -> None:
    project.write("notes.md", "work\n")
    project.save("work on a branch")
    before = project.must("rev-parse", "main")
    for command in (
        "branch -f main feat/m9-example",
        "update-ref refs/heads/main feat/m9-example",
        "branch -M feat/m9-example main",
        "branch -D main",
        "fetch . feat/m9-example:main",
    ):
        assert project.git(*command.split()).code != 0, command
        assert project.must("rev-parse", "main") == before, command
    project.must("switch", "-q", "main")
    for command in (
        "merge --ff-only feat/m9-example",
        "reset --hard feat/m9-example",
        "rebase feat/m9-example",
    ):
        project.must("reset", "-q", "--hard")
        assert project.must("status", "--porcelain") == "", "git itself refuses a rebase on unclean work"
        assert project.git(*command.split()).code != 0, command
        assert project.must("rev-parse", "main") == before, command
        project.git("rebase", "--abort")


def test_main_can_follow_a_merged_pull_request(project: Project) -> None:
    project.write("notes.md", "merged on GitHub\n")
    project.save("merged pull request")
    merged = project.must("rev-parse", "HEAD")
    project.must("-c", f"core.hooksPath={project.remote}", "push", "-q", "origin", "HEAD:main")
    project.must("switch", "-q", "main")
    pull = project.git("pull", "-q", "--ff-only", "origin", "main")
    assert pull.code == 0, pull.out
    assert project.must("rev-parse", "main") == merged


def test_git_itself_refuses_changing_or_deleting_remote_main(project: Project) -> None:
    project.write("notes.md", "work\n")
    project.save("work on a branch")
    before = project.must("ls-remote", "origin", "refs/heads/main")
    for target in ("HEAD:main", "+HEAD:refs/heads/main", ":main"):
        push = project.git("push", "origin", target)
        assert push.code != 0 and "pull request" in push.out, target
    assert project.must("ls-remote", "origin", "refs/heads/main") == before


def test_first_push_that_creates_main_is_allowed(project: Project) -> None:
    empty = project.remote.with_name("empty.git")
    project.must("init", "-q", "--bare", str(empty))
    result = project.git("push", str(empty), "main")
    assert result.code == 0, result.out
    assert "refs/heads/main" in project.must("ls-remote", str(empty))


def test_hook_is_switched_on() -> None:
    settings = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    tools = {
        tool
        for group in settings["hooks"]["PreToolUse"]
        if any("protect_main.py" in hook["command"] for hook in group["hooks"])
        for tool in group["matcher"].split("|")
    }
    assert {"Bash", "PowerShell"} <= tools
