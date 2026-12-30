"""Shared fixtures: a temporary project that contains the real guardrails."""

from __future__ import annotations

import io
import json
import os
import runpy
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUARD_PATHS = (".claude", ".githooks", ".gitleaks.toml", "tools", "pyproject.toml", "uv.lock")
MILESTONE = """# M9: Example

**Status:** Accepted

| ID | Requirement | Proof |
|---|---|---|
| M9-R1 | Adding works | Test |
| M9-R2 | The guide is clear | Manual: a new reader follows it without help |
"""
DECISIONS = """# Decisions

| ID | Date | Decision | Why | By | Type | Status |
|---|---|---|---|---|---|---|
| D-001 | 2026-01-01 | Example | Example | User | Explicit | Accepted |
"""
TEST_FILE = """import pytest


@pytest.mark.requirement("M9-R1")
def test_adding() -> None:
    assert 1 + 1 == 2
"""


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Expect failure from tests whose requirement is still listed in pending.txt."""
    lines = (ROOT / "tests" / "pending.txt").read_text(encoding="utf-8").splitlines()
    pending = {line.strip() for line in lines if line.strip() and not line.startswith("#")}
    for item in items:
        for marker in item.iter_markers("requirement"):
            if marker.args[0] in pending:
                item.add_marker(pytest.mark.xfail(reason=f"{marker.args[0]} is not built yet", strict=False))


@dataclass
class Result:
    """Outcome of a command: exit code and everything it printed."""

    code: int
    out: str

    @property
    def decision(self) -> str:
        """The permission decision a Claude hook returned: allow, deny or ask."""
        if self.code != 0:
            return f"crashed: {self.out}"
        if not self.out.strip():
            return "allow"
        output = json.loads(self.out).get("hookSpecificOutput", {})
        return str(output.get("permissionDecision", "allow"))


@dataclass
class Project:
    """A temporary git project with the guardrails installed."""

    path: Path
    remote: Path

    def run(self, *args: str, stdin: str = "", hide_tools: bool = False) -> Result:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GITHUB_"))}
        env["CLAUDE_PROJECT_DIR"] = str(self.path)
        if hide_tools:  # Keep only git, as on a machine where nothing else is installed.
            env["PATH"] = str(Path(shutil.which("git") or "").parent)
            env.pop("LOCALAPPDATA", None)
        done = subprocess.run(
            args, cwd=self.path, env=env, input=stdin, capture_output=True, text=True, encoding="utf-8"
        )
        return Result(done.returncode, done.stdout + done.stderr)

    def git(self, *args: str) -> Result:
        return self.run("git", *args)

    def must(self, *args: str) -> str:
        """Run a git command that has to succeed for the test to make sense."""
        result = self.git(*args)
        assert result.code == 0, f"setup failed: git {args}: {result.out}"
        return result.out.strip()

    def write(self, name: str, text: str, encoding: str = "utf-8") -> Path:
        target = self.path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding=encoding, newline="\n")
        return target

    def save(self, message: str = "setup", *options: str) -> None:
        """Commit everything without the hooks, to prepare a situation for a test."""
        self.must("add", "-A")
        self.must(
            "-c", f"core.hooksPath={self.remote}", "commit", "-q", "--allow-empty", "-m", message, *options
        )

    def merge_on_github(self, how: str = "fast-forward") -> None:
        """The user merges this branch's pull request on GitHub, and this machine hears about it."""
        parents = {"fast-forward": [], "merge": ["origin/main", "HEAD"], "squash": ["origin/main"]}[how]
        commit = self.must("rev-parse", "HEAD")
        if parents:
            links = [arg for parent in parents for arg in ("-p", parent)]
            commit = self.must("commit-tree", "HEAD^{tree}", *links, "-m", "Merge the pull request")
        self.must("update-ref", "refs/on-github", commit)
        self.must("--git-dir", str(self.remote), "fetch", "-q", str(self.path), "refs/on-github:main")
        self.must("update-ref", "-d", "refs/on-github")
        self.must("fetch", "-q", "origin")

    def merge_with_conflict(self, resolution: str) -> None:
        """Merge two branches that disagree about notes.md, and settle it with this text."""
        self.write("notes.md", "one\n")
        self.save("one side")
        self.must("switch", "-q", "-c", "other", "main")
        self.write("notes.md", "two\n")
        self.save("other side")
        self.must("switch", "-q", "feat/m9-example")
        assert self.git("merge", "other").code != 0, "the test needs a conflict"
        self.write("notes.md", resolution)
        self.save("merge")
        assert len(self.must("rev-list", "--parents", "-1", "HEAD").split()) == 3

    def commit(self, name: str, text: str) -> Result:
        """Commit one file with the hooks active."""
        self.write(name, text)
        self.must("add", name)
        return self.git("commit", "-q", "-m", "change")

    def hook(self, script: str, **payload: object) -> Result:
        """Run one of the real hooks as Claude Code would, but inside this process to save time."""
        out = io.StringIO()
        code = 0
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("CLAUDE_PROJECT_DIR", str(self.path))
            patch.chdir(self.path)
            patch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
            patch.setattr(sys, "stdout", out)
            try:
                runpy.run_path(str(ROOT / ".claude" / "hooks" / script), run_name="__main__")
            except SystemExit as stop:
                code = stop.code if isinstance(stop.code, int) else int(stop.code is not None)
        return Result(code, out.getvalue())

    def tool(self, script: str, tool: str, **tool_input: str) -> str:
        return self.hook(script, hook_event_name="PreToolUse", tool_name=tool, tool_input=tool_input).decision

    def edit(self, name: str) -> str:
        """Ask the gate whether Claude may write this file, both ways Claude can name it."""
        absolute = self.tool("gates.py", "Write", file_path=str(self.path / name), content="x")
        relative = self.tool("gates.py", "Edit", file_path=name, old_string="a", new_string="b")
        assert absolute == relative, f"{name}: absolute path gave {absolute}, relative gave {relative}"
        return absolute

    def shell(self, command: str) -> str:
        bash = self.tool("gates.py", "Bash", command=command)
        assert bash == self.tool("gates.py", "PowerShell", command=command)
        return bash

    def say(self, prompt: str) -> None:
        """The user types a message."""
        result = self.hook("record_prompt.py", hook_event_name="UserPromptSubmit", prompt=prompt)
        assert result.code == 0, result.out

    def review(
        self,
        agent: str,
        reply: str = "Verdict: PASS",
        between: Callable[[], object] | None = None,
        run: str = "1",
    ) -> None:
        """A review agent starts, optionally something changes, and it replies."""
        common = {"agent_id": f"{agent}-{run}", "agent_type": agent}
        start = self.hook("record_review.py", hook_event_name="SubagentStart", **common)
        assert start.code == 0, start.out
        if between:
            between()
        stop = self.hook(
            "record_review.py", hook_event_name="SubagentStop", last_assistant_message=reply, **common
        )
        assert stop.code == 0, stop.out

    def check(self, *names: str, ci: bool = False, hide_tools: bool = False) -> Result:
        extra = ["--ci"] if ci else []
        command = [sys.executable, "tools/check.py", "--only", ",".join(names), *extra]
        result = self.run(*command, hide_tools=hide_tools)
        # A crash or a missing command must not look like a check that found a problem.
        assert result.code in (0, 1), f"the check itself broke: {result.out}"
        assert (result.code == 1) == any(f"FAILED {name}" in result.out for name in names), result.out
        return result


def link_environment(target: Path) -> None:
    """Share the installed tools with a temporary project instead of installing them again."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(ROOT / ".venv"), str(target / ".venv"))
    else:
        (target / ".venv").symlink_to(ROOT / ".venv")


@pytest.fixture(scope="session")
def template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the example project once; each test gets its own copy."""
    base = tmp_path_factory.mktemp("template")
    made = Project(base / "my project (1)", base / "remote.git")
    made.path.mkdir()
    for name in GUARD_PATHS:
        source = ROOT / name
        if source.is_dir():
            shutil.copytree(source, made.path / name, ignore=shutil.ignore_patterns("__pycache__"))
        elif source.exists():
            shutil.copy(source, made.path / name)

    made.write(".gitignore", ".venv\n__pycache__/\n.*_cache/\ntarget/\n")
    made.write("README.md", "# Example\n")
    made.write("decisions.md", DECISIONS)
    made.write("milestones/M9.md", MILESTONE)
    made.write("tests/pending.txt", "")
    made.write("tests/test_example.py", TEST_FILE)
    made.must("init", "-q", "-b", "main")
    for key, value in (("name", "Example"), ("email", "dev@example.com")):
        made.must("config", f"user.{key}", value)
    made.must("config", "core.autocrlf", "false")
    made.save()
    made.run("git", "init", "-q", "--bare", "-b", "main", str(made.remote))
    made.must("remote", "add", "origin", "../remote.git")
    made.must("push", "-q", "origin", "main")
    made.must("switch", "-q", "-c", "feat/m9-example")
    made.must("config", "core.hooksPath", ".githooks")
    return base


@pytest.fixture
def project(template: Path, tmp_path: Path) -> Project:
    """A project on branch feat/m9-example, with main already on the remote."""
    base = tmp_path / "work"
    shutil.copytree(template, base)
    made = Project(base / "my project (1)", base / "remote.git")
    link_environment(made.path)
    return made
